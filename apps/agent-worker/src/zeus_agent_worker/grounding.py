"""Citations, grounding and the streaming text filter.

* Sources are registered ONLY from tool results (chicago-data citations, Tavily
  result URLs). The model cites with ``[[url]]``; the filter maps registered
  URLs to ``[n]`` footnotes and silently drops unregistered ones (counted as
  ungrounded — surfaced in traces and evals).
* ``<<OUTCOME:…>>`` markers are stripped from visible text and captured.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

from zeus_agent_worker.events import Citation, TrustLevel

_OFFICIAL_SUFFIXES = (
    ".gov",
    ".us",
    "cityofchicago.org",
    "cookcountyil.gov",
    "illinois.gov",
    "chicago.gov",
    "cookcountyassessor.com",
    "cookcountytreasurer.com",
    "cookcountyclerkil.gov",
    "cookcountyboardofreview.com",
    "naic.org",
)
_VETTED_DOMAINS = (
    "legalaidchicago.org",
    "carpls.org",
    "tenants-rights.org",
    "lcbh.org",
    "illinoislegalaid.org",
    "hud.gov",
    "consumerfinance.gov",
    "988lifeline.org",
    "comed.com",
    "peoplesgasdelivery.com",
    "iii.org",
)
_NEWS_DOMAINS = (
    "chicagotribune.com",
    "suntimes.com",
    "wbez.org",
    "blockclubchicago.org",
    "chicago.suntimes.com",
    "apnews.com",
    "reuters.com",
)


def trust_level_for(url: str) -> TrustLevel:
    host = (urlparse(url).hostname or "").lower()
    if any(host == d or host.endswith("." + d) for d in _VETTED_DOMAINS):
        return "vetted"
    if any(host.endswith(s) for s in _OFFICIAL_SUFFIXES):
        return "official"
    if any(host == d or host.endswith("." + d) for d in _NEWS_DOMAINS):
        return "news"
    return "web"


@dataclass
class SourceRegistry:
    by_url: dict[str, Citation] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)
    used: list[str] = field(default_factory=list)  # citation ids in order of first use
    ungrounded: list[str] = field(default_factory=list)

    def register(
        self, url: str, title: str, as_of: str | None = None, trust: TrustLevel | None = None
    ) -> None:
        if not url or url in self.by_url:
            return
        self.order.append(url)
        self.by_url[url] = Citation(
            id=f"c{len(self.order)}",
            title=title or url,
            url=url,
            trust_level=trust or trust_level_for(url),
            as_of=as_of,
        )

    def register_tool_result(self, tool_name: str, payload: object) -> dict | None:
        """Register sources from one tool result; returns parsed JSON (if any)."""
        data = _as_json(payload)
        if data is None:
            return None
        if "chicago-data" in tool_name and isinstance(data, dict):
            for c in data.get("citations") or []:
                if isinstance(c, dict):
                    # label by the source's actual domain (City/County portals → official)
                    self.register(c.get("url", ""), c.get("title", ""), c.get("as_of"))
            # Nested per-row sources (live conditions, insurer product facts) are citable too;
            # the tools tell the model to cite them.
            for c in _nested_sources(data):
                self.register(c.get("url", ""), c.get("title", ""), c.get("as_of"))
        elif "tavily" in tool_name:
            for r in _iter_results(data):
                self.register(r.get("url", ""), r.get("title", ""))
        return data if isinstance(data, dict) else {"items": data}

    def cite(self, url: str) -> str | None:
        c = self.by_url.get(url.strip())
        if c is None:
            self.ungrounded.append(url)
            return None
        if c.id not in self.used:
            self.used.append(c.id)
        return c.id

    def number(self, cid: str) -> int:
        return self.used.index(cid) + 1

    def cited(self) -> list[Citation]:
        by_id = {c.id: c for c in self.by_url.values()}
        return [by_id[i] for i in self.used]


def _as_json(payload: object) -> object | None:
    # MCP tool results arrive as a list of content blocks: [{"type": "text", "text": "…json…"}]
    if (
        isinstance(payload, list)
        and payload
        and all(isinstance(p, dict) and p.get("type") == "text" for p in payload)
    ):
        payload = "".join(p.get("text", "") for p in payload)
    if isinstance(payload, (dict, list)):
        return payload
    if isinstance(payload, str):
        try:
            return json.loads(payload)
        except json.JSONDecodeError:
            return None
    return None


def _nested_sources(data: object, depth: int = 0):
    """Yield ``{url, title}`` dicts found under any ``sources`` list (bounded depth)."""
    if depth > 6:
        return
    if isinstance(data, dict):
        for key, value in data.items():
            if key == "sources" and isinstance(value, list):
                for s in value:
                    if isinstance(s, dict) and str(s.get("url", "")).startswith("https://"):
                        yield s
            elif isinstance(value, (dict, list)):
                yield from _nested_sources(value, depth + 1)
    elif isinstance(data, list):
        for v in data:
            yield from _nested_sources(v, depth + 1)


def _iter_results(data: object):
    if isinstance(data, dict):
        for key in ("results", "sources", "items"):
            if isinstance(data.get(key), list):
                yield from (r for r in data[key] if isinstance(r, dict))
    elif isinstance(data, list):
        yield from (r for r in data if isinstance(r, dict))


_OUTCOME = re.compile(r"<<OUTCOME:(resolved|escalated)>>")
_NEXT_STEP = re.compile(r"<<NEXT_STEP:\s*(.+?)\s*(?:\|\s*(.+?)\s*)?>>", re.S)


class StreamFilter:
    """Incrementally turns model text into visible text.

    Holds back any partial ``[[…]]`` or ``<<…>>`` span until it is complete.
    """

    def __init__(self, sources: SourceRegistry) -> None:
        self._sources = sources
        self._buf = ""
        self.outcome: str | None = None
        self.next_step: dict | None = None  # the "bolt of clarity", captured from <<NEXT_STEP:…>>
        self.visible = ""

    def feed(self, chunk: str) -> str:
        if self.outcome is not None:
            return ""  # the outcome marker is the last line; anything after it is discarded
        self._buf += chunk
        out, rest = self._process(self._buf, final=False)
        self._buf = rest
        self.visible += out
        return out

    def flush(self) -> str:
        if self.outcome is not None and not self._buf:
            return ""
        out, _ = self._process(self._buf, final=True)
        self._buf = ""
        self.visible += out
        return out

    def _process(self, text: str, final: bool) -> tuple[str, str]:
        out: list[str] = []
        i = 0
        while i < len(text):
            if text.startswith("[[", i):
                end = text.find("]]", i + 2)
                if end == -1:
                    if final:
                        break  # drop dangling citation
                    return "".join(out), text[i:]
                cid = self._sources.cite(text[i + 2 : end])
                if cid:
                    out.append(f"[^{cid}]")  # UI renders numbered footnotes (contracts §4)
                i = end + 2
            elif text.startswith("<<", i):
                end = text.find(">>", i + 2)
                if end == -1:
                    if final:
                        break
                    return "".join(out), text[i:]
                ns = _NEXT_STEP.fullmatch(text[i : end + 2])
                if ns and self.next_step is None:
                    self.next_step = {
                        "title": ns.group(1).strip()[:120],
                        "detail": (ns.group(2) or "").strip()[:400],
                        "action": None,
                    }
                m = _OUTCOME.fullmatch(text[i : end + 2])
                if m:
                    self.outcome = m.group(1)
                    return "".join(out), ""  # drop everything after the marker
                i = end + 2
            elif not final and text[i] in "[<" and i == len(text) - 1:
                return "".join(out), text[i:]  # might be the start of a marker
            else:
                out.append(text[i])
                i += 1
        return "".join(out).replace(" \n", "\n"), ""
