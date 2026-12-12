"""Insurance averages → ``serving.insurance_averages`` (product decision 2026-12-12).

Two kinds of figures, always labelled:

* **Official (NAIC)** — Illinois statewide average annual premium by policy form
  (HO-3 homeowners, HO-4 renters, HO-6 condo) from the NAIC Homeowners Report.
  Parsed by anchoring on Illinois' own exposure (house-years) figures and recomputing
  ``premium / exposure``; the value is published ONLY if it matches NAIC's stated
  average within $2. (PDF text interleaves state pages: a positional read once picked
  up Indiana's row — this cross-check makes that impossible.)
* **Marketplace estimates** — Chicago-wide averages published by quote-comparison
  sites, labelled ``estimate`` with trust ``web``. Each source's figure is kept
  separately (never blended), and only if it is in a plausible range.

Neighborhood-level averages are not published by any official source.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy import text
from sqlalchemy.engine import Engine

TAVILY_SEARCH = "https://api.tavily.com/search"
TAVILY_EXTRACT = "https://api.tavily.com/extract"
NAIC_DOMAINS = ("content.naic.org", "naic.org")
MARKETPLACE_DOMAINS = (
    "thezebra.com",
    "insurify.com",
    "insurancequotes.com",
    "valuepenguin.com",
    "policygenius.com",
)
TTL = timedelta(days=30)
# NAIC's stable slug for the latest Homeowners Report; search is the fallback.
NAIC_REPORT_URL = (
    "https://content.naic.org/sites/default/files/publication-hmr-zu-homeowners-report.pdf"
)
NAIC_QUERIES = (
    "NAIC Dwelling Fire Homeowners Owner-Occupied and Homeowners Tenant Condominium Insurance "
    "Report average premium by state",
    "NAIC homeowners insurance report average premium by state PDF",
)

DDL = """
create table if not exists serving.insurance_averages (
    scope text not null check (scope in ('state', 'citywide', 'zip', 'community_area')),
    scope_key text not null,
    line text not null check (line in ('homeowners', 'renters', 'condo')),
    basis text not null check (basis in ('official', 'estimate')),
    source_key text not null,
    annual_usd float8 not null,
    data_year int,
    source_title text not null,
    source_url text not null,
    trust_level text not null,
    retrieved_at timestamptz not null,
    expires_at timestamptz,
    primary key (scope, scope_key, line, basis, source_key)
)
"""

_FORMS = {"homeowners": "HO-3", "renters": "HO-4", "condo": "HO-6"}


@dataclass
class Avg:
    scope: str
    scope_key: str
    line: str
    basis: str
    source_key: str
    annual_usd: float
    data_year: int | None
    source_title: str
    source_url: str
    trust_level: str
    retrieved_at: datetime
    expires_at: datetime


def _num(s: str) -> float:
    return float(s.replace(",", "").replace("$", ""))


# --------------------------------------------------------------------------- NAIC (official)
def _state_exposures(t: str, state: str) -> dict[str, float]:
    """Table 2 rows give house-years by form: DW, HO-1, HO-2, HO-3, HO-4 then HO-5, HO-6, HO-8."""
    n = r"([\d,]+\.\d)\s+[\d.]+"
    first = re.search(rf"\b{state}\s+{n}\s+{n}\s+{n}\s+{n}\s+{n}", t)
    out: dict[str, float] = {}
    if not first:
        return out
    dw, _ho1, _ho2, ho3, ho4 = (_num(first.group(i)) for i in range(1, 6))
    out.update({"HO-3": ho3, "HO-4": ho4})
    # Table 2's second block (HO-5, HO-6, HO-8, total) has the same shape as Table 1's row
    # (DF, owner-occupied, tenant/condo, total); Table 1's starts with the DF exposure.
    for m in re.finditer(rf"\b{state}\s+{n}\s+{n}\s+{n}\s+([\d,]+\.\d)\s+100\.0", t):
        if abs(_num(m.group(1)) - dw) > 0.05:
            out["HO-6"] = _num(m.group(2))
            break
    return out


_TOTAL_ROW = re.compile(
    r"Total Exposure\s+(?P<exp>(?:[\d,]+\.\d\s+[\d.]+\s+)+)"
    r"Premium\s+(?P<prem>(?:[\d,]+\s+[\d.]+\s+)+)"
    r"Average\s+(?P<avg>(?:\$[\d,]+\s*)+)"
)


def total_rows(t: str) -> list[list[tuple[float, float, float]]]:
    """Every 'Total' row as columns of (exposure, premium, stated average)."""
    rows = []
    for m in _TOTAL_ROW.finditer(t):
        exps = [_num(x) for x in re.findall(r"([\d,]+\.\d)\s+[\d.]+", m.group("exp"))]
        prems = [_num(x) for x in re.findall(r"([\d,]+)\s+[\d.]+", m.group("prem"))]
        avgs = [_num(x) for x in re.findall(r"\$([\d,]+)", m.group("avg"))]
        if len(exps) == len(prems) == len(avgs):
            rows.append(list(zip(exps, prems, avgs, strict=True)))
    return rows


def naic_state_averages(t: str, state: str = "Illinois") -> dict[str, float]:
    """{form: average annual premium}, published only when premium/exposure ≈ stated average.

    The column is identified by the state's own exposure for that form (Table 2), never by
    position, so an interleaved neighbouring state's row can't be picked up.
    """
    exposures = _state_exposures(t, state)
    out: dict[str, float] = {}
    for row in total_rows(t):
        for exp, prem, stated in row:
            for form, want in exposures.items():
                if form not in out and abs(exp - want) < 0.05 and abs(prem / exp - stated) <= 2.0:
                    out[form] = float(round(prem / exp))
    return out


def _report_year(t: str) -> int | None:
    m = re.search(r"Data for (\d{4})", t)
    return int(m.group(1)) if m else None


# --------------------------------------------------------------------------- marketplace estimates
_RANGES = {"homeowners": (400, 10000), "renters": (60, 800)}
_SENTENCE = re.compile(r"[^.]{0,220}\.")
_MONEY = re.compile(r"\$([\d,]{2,6})(?:\s*(?:/|per\s+)(yr|year|mo|month))?", re.I)


def estimate_from_text(line: str, content: str) -> float | None:
    """First explicit Chicago average for this line in the text, annualized; else None."""
    words = {"homeowners": ("home", "homeowner"), "renters": ("renter",)}[line]
    for sent in _SENTENCE.findall(content):
        low = sent.lower()
        if "chicago" not in low or "average" not in low or not any(w in low for w in words):
            continue
        for amt, unit in _MONEY.findall(sent):
            v = _num(amt)
            if unit and unit.lower().startswith("mo"):
                v *= 12
            lo, hi = _RANGES[line]
            if lo <= v <= hi:
                return v
    return None


# --------------------------------------------------------------------------- fetch + store
def _tavily(client: httpx.Client, key: str, url: str, body: dict[str, Any]) -> dict[str, Any]:
    r = client.post(url, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=90)
    r.raise_for_status()
    return r.json()


def fetch(api_key: str, now: datetime | None = None) -> tuple[list[Avg], dict[str, str]]:
    now = now or datetime.now(UTC)
    rows: list[Avg] = []
    status: dict[str, str] = {}
    with httpx.Client() as client:
        # 1) official NAIC report (latest): stable URL first, then search results.
        candidates = [NAIC_REPORT_URL]
        for q in NAIC_QUERIES:
            found = _tavily(
                client,
                api_key,
                TAVILY_SEARCH,
                {"query": q, "include_domains": list(NAIC_DOMAINS), "max_results": 8},
            )
            for r in found.get("results", []):
                u = r.get("url", "")
                if (
                    u.endswith(".pdf")
                    and (urlparse(u).hostname or "").endswith(NAIC_DOMAINS)
                    and "report" in u.lower()
                    and u not in candidates
                ):
                    candidates.append(u)
        status["naic"] = "no verifiable Illinois averages found"
        for url in candidates[:3]:
            ex = _tavily(
                client, api_key, TAVILY_EXTRACT, {"urls": [url], "extract_depth": "advanced"}
            )
            t = ((ex.get("results") or [{}])[0]).get("raw_content", "")
            avgs = naic_state_averages(t)  # only verified figures come back
            if not avgs:
                continue
            year = _report_year(t)
            for line, form in _FORMS.items():
                if form in avgs:
                    rows.append(
                        Avg(
                            "state",
                            "IL",
                            line,
                            "official",
                            "naic",
                            avgs[form],
                            year,
                            f"NAIC Homeowners Report (data for {year}): Illinois {form} average",
                            url,
                            "official",
                            now,
                            now + TTL,
                        )
                    )
            status["naic"] = f"ok {avgs} (data year {year})"
            break

        # 2) marketplace estimates (Chicago-wide), one figure per source
        for line in ("homeowners", "renters"):
            res = _tavily(
                client,
                api_key,
                TAVILY_SEARCH,
                {
                    "query": f"average cost of {line} insurance in Chicago Illinois per year",
                    "include_domains": list(MARKETPLACE_DOMAINS),
                    "max_results": 8,
                    "time_range": "year",
                },
            )
            seen = 0
            for r in res.get("results", []):
                host = (urlparse(r.get("url", "")).hostname or "").lower()
                src = next((d for d in MARKETPLACE_DOMAINS if host.endswith(d)), None)
                if not src or any(x.source_key == src and x.line == line for x in rows):
                    continue
                v = estimate_from_text(line, str(r.get("content") or ""))
                if v is None:
                    continue
                rows.append(
                    Avg(
                        "citywide",
                        "chicago",
                        line,
                        "estimate",
                        src,
                        v,
                        None,
                        str(r.get("title") or src)[:160],
                        r["url"],
                        "web",
                        now,
                        now + TTL,
                    )
                )
                seen += 1
            status[f"estimates_{line}"] = f"{seen} source(s)"
    return rows, status


def upsert(engine: Engine, rows: list[Avg]) -> None:
    with engine.begin() as conn:
        conn.execute(text(DDL))
        for r in rows:
            conn.execute(
                text(
                    "insert into serving.insurance_averages values (:scope, :scope_key, :line, "
                    ":basis, :source_key, :annual_usd, :data_year, :source_title, :source_url, "
                    ":trust_level, :retrieved_at, :expires_at) on conflict (scope, scope_key, "
                    "line, basis, source_key) do update set annual_usd = excluded.annual_usd, "
                    "data_year = excluded.data_year, source_title = excluded.source_title, "
                    "source_url = excluded.source_url, trust_level = excluded.trust_level, "
                    "retrieved_at = excluded.retrieved_at, expires_at = excluded.expires_at"
                ),
                r.__dict__,
            )


def refresh(engine: Engine, api_key: str) -> dict[str, str]:
    rows, status = fetch(api_key)
    upsert(engine, rows)
    return status
