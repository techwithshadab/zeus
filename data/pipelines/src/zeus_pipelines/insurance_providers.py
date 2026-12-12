"""Insurance providers directory → ``serving.insurance_providers`` (contracts §6, ADR-0005).

A neutral directory of the top 10 Illinois insurer groups by market share. Nothing is
recommended, nothing is called "best", and every value is sourced or left null/unknown.

Sources (all fetched via Tavily with ``include_domains`` allowlists; the allowlist is
re-checked on every URL that comes back):

* **Market share**: the NAIC *Market Share Reports for Property/Casualty Groups and
  Companies by State* (PDF on content.naic.org). The "BY STATE BY GROUP — 04 Homeowners
  Multiple Peril" table for Illinois is parsed deterministically (regex over the extracted
  PDF text) and validated (ranks 1..N, cumulative share = running sum). If the table cannot
  be found or fails validation, nothing is written for that line.
* **Renters**: NAIC reports homeowners multiple peril (which includes tenant/HO-4 policies)
  as ONE line; no official source publishes a separate renters ranking, so the renters line
  is skipped and logged rather than invented.
* **Product facts** (HO-3, HO-6 condo, renters, sewer-backup endorsement): ONLY from the
  insurer's own domain (Tavily search with that single domain in ``include_domains``, then
  Tavily extract). Rules are explicit and only ever set ``True`` with a quoted piece of
  evidence; absence of a mention is ``null``, never ``False``. Educational/blog pages are
  ignored (they describe insurance in general, not the insurer's offer).
* **Complaint index**: NAIC computes it per *company* (NAIC company code) in its Consumer
  Insurance Search app, while the ranking is per *group*. Attaching one company's index to a
  group would misrepresent it, and the CIS app is not retrievable as static text, so it stays
  null unless a future source gives a group-level figure.
* **Average premium**: no official source publishes it per insurer → always null.

``official_site_url`` is the insurer's homepage from a small curated registry keyed by NAIC
group code (no affiliate/quote-funnel links, no tracking parameters).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy import text
from sqlalchemy.engine import Engine

TAVILY_SEARCH_URL = "https://api.tavily.com/search"
TAVILY_EXTRACT_URL = "https://api.tavily.com/extract"

DDL = """
create table if not exists serving.insurance_providers (
    line text not null check (line in ('homeowners', 'renters')),
    rank_by_market_share int not null,
    insurer_name text not null,
    naic_group_code text,
    market_share_pct float8,
    market_share_year int,
    market_share_source_url text not null,
    writes_new_policies_il text not null default 'unknown'
        check (writes_new_policies_il in ('yes', 'no', 'unknown')),
    products jsonb not null default '{}',
    complaint_index float8,
    complaint_index_year int,
    complaint_source_url text,
    average_premium_usd float8,
    average_premium_source_url text,
    official_site_url text,
    sources jsonb not null default '[]',
    retrieved_at timestamptz not null,
    expires_at timestamptz,
    primary key (line, insurer_name)
)
"""

TTL = timedelta(days=35)  # refreshed monthly; NAIC market share is annual
MAX_PROVIDERS = 10
LINES = ("homeowners", "renters")
OFFICIAL_DOMAINS = ("naic.org", "content.naic.org", "insurance.illinois.gov")
NAIC_MSR_QUERY = (
    "NAIC Market Share Reports for Property/Casualty Groups and Companies by State "
    "Homeowners Multiple Peril"
)
# NAIC line per Zeus line. None = no official separate ranking is published.
NAIC_LINE = {"homeowners": "04 - Homeowners Multiple Peril", "renters": None}
PRODUCT_KEYS = ("ho3", "ho6_condo", "renters", "sewer_backup_endorsement")


@dataclass(frozen=True)
class Insurer:
    name: str  # brand name shown to Residents
    domain: str  # the insurer's own registrable domain
    homepage: str  # plain homepage: no affiliate, quote funnel or tracking parameters


# Curated: NAIC group code → the group's own brand and homepage (configuration, not data).
INSURERS: dict[str, Insurer] = {
    "176": Insurer("State Farm", "statefarm.com", "https://www.statefarm.com/"),
    "8": Insurer("Allstate", "allstate.com", "https://www.allstate.com/"),
    "50": Insurer("COUNTRY Financial", "countryfinancial.com", "https://www.countryfinancial.com/"),
    "473": Insurer("American Family Insurance", "amfam.com", "https://www.amfam.com/"),
    "69": Insurer("Farmers Insurance", "farmers.com", "https://www.farmers.com/"),
    "3548": Insurer("Travelers", "travelers.com", "https://www.travelers.com/"),
    "111": Insurer("Liberty Mutual", "libertymutual.com", "https://www.libertymutual.com/"),
    "200": Insurer("USAA", "usaa.com", "https://www.usaa.com/"),
    "213": Insurer("Erie Insurance", "erieinsurance.com", "https://www.erieinsurance.com/"),
    "280": Insurer("Auto-Owners Insurance", "auto-owners.com", "https://www.auto-owners.com/"),
    "140": Insurer("Nationwide", "nationwide.com", "https://www.nationwide.com/"),
    "155": Insurer("Progressive", "progressive.com", "https://www.progressive.com/"),
    "626": Insurer("Chubb", "chubb.com", "https://www.chubb.com/"),
}


def host_allowed(url: str, domains: tuple[str, ...] | list[str]) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in domains)


# --------------------------------------------------------------------------- market share
@dataclass(frozen=True)
class ShareRow:
    rank: int
    group_code: str
    naic_name: str
    share_pct: float
    cumulative_pct: float
    direct_written_premium_thousands: int


_ROW = re.compile(
    r"(?<!\S)(\d{1,2}) (\d{1,6}) ([A-Z0-9][A-Z0-9&'.,/()\- ]*?) "
    r"% (\d{1,3}\.\d{2}) % (\d{1,3}\.\d{2}) ([\d,]+) ([\d,]+)"
)
_STATE_TOTAL = re.compile(r"\*{0,2}STATE TOTAL\*{0,2}")
_REPORT_YEAR = re.compile(r"(20\d\d) Market Share Reports? [Ff]or Property/Casualty Groups")


def report_year(report_text: str) -> int | None:
    m = _REPORT_YEAR.search(report_text[:20000])
    return int(m.group(1)) if m else None


def parse_state_line_table(
    report_text: str, state: str = "Illinois", naic_line: str = "04 - Homeowners Multiple Peril"
) -> list[ShareRow]:
    """The top groups for one state and line from the NAIC 'BY STATE BY GROUP' section.

    Returns [] unless a complete, internally consistent table is found.
    """
    start = report_text.find(f"BY STATE BY GROUP {naic_line}")
    if start < 0:
        return []
    line_no = naic_line.split(" ", 1)[0]
    end = None
    for nxt in re.finditer(r"BY STATE BY GROUP (\d\d(?:\.\d)?) - ", report_text[start:]):
        if nxt.group(1) != line_no:
            end = start + nxt.start()
            break
    section = report_text[start:end]
    state_re = re.compile(rf"(?<![A-Za-z]){re.escape(state)}(?![A-Za-z])")
    for block in _STATE_TOTAL.split(section):
        rows = [
            ShareRow(
                rank=int(m.group(1)),
                group_code=m.group(2),
                naic_name=m.group(3).strip(),
                cumulative_pct=float(m.group(4)),
                share_pct=float(m.group(5)),
                direct_written_premium_thousands=int(m.group(6).replace(",", "")),
            )
            for m in _ROW.finditer(block)
        ]
        if not rows or not state_re.search(block):
            continue
        # The state name sits inside the rank-1 row; keep the rows of THIS state's table only.
        first = next((i for i, r in enumerate(rows) if r.rank == 1), None)
        if first is None:
            continue
        rows = rows[first:]
        return rows if _consistent(rows) else []
    return []


def _consistent(rows: list[ShareRow]) -> bool:
    if [r.rank for r in rows] != list(range(1, len(rows) + 1)):
        return False
    running = 0.0
    for r in rows:
        if not 0 < r.share_pct <= 100:
            return False
        running += r.share_pct
        if abs(running - r.cumulative_pct) > 0.1:
            return False
    return True


def pick_market_share_report(payload: dict[str, Any]) -> tuple[str, str] | None:
    """Newest NAIC 'P&C Groups and Companies by State' PDF from a Tavily search → (url, title)."""
    best: tuple[int, str, str] | None = None
    for r in payload.get("results") or []:
        url = str(r.get("url") or "")
        title = str(r.get("title") or "")
        if not url.lower().endswith(".pdf") or not host_allowed(url, OFFICIAL_DOMAINS):
            continue
        blob = f"{title} {r.get('content') or ''}"
        if "msr-pb" not in url.lower() and not re.search(
            r"Market Share Reports? [Ff]or Property/Casualty Groups", blob
        ):
            continue
        m = re.search(r"(20\d\d) Market Share", title) or re.search(r"(20\d\d)", url)
        year = int(m.group(1)) if m else 0
        if best is None or year > best[0]:
            best = (year, url, title)
    return (best[1], best[2]) if best else None


# --------------------------------------------------------------------------- product facts
# Path segments of pages that explain insurance in general rather than state the insurer's offer.
_EDUCATIONAL = re.compile(
    r"/[^/]*(blog|news|insight|resource|learn|article|advice|tips|guide|knowledge|faq|answers|"
    r"librar|glossary|stories|planning|common-topics|what-is|how-to|does-|should-)[^/]*(/|$)",
    re.I,
)
_US_STATES = {
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut",
    "delaware", "florida", "georgia", "hawaii", "idaho", "indiana", "iowa", "kansas",
    "kentucky", "louisiana", "maine", "maryland", "massachusetts", "michigan", "minnesota",
    "mississippi", "missouri", "montana", "nebraska", "nevada", "new-hampshire", "new-jersey",
    "new-mexico", "new-york", "north-carolina", "north-dakota", "ohio", "oklahoma", "oregon",
    "pennsylvania", "rhode-island", "south-carolina", "south-dakota", "tennessee", "texas",
    "utah", "vermont", "virginia", "washington", "west-virginia", "wisconsin", "wyoming",
}  # fmt: skip
_IMAGE = re.compile(r"\.(png|jpe?g|gif|svg|webp|ico)$", re.I)
_LINK = re.compile(r"(?<!!)\[([^\]\n]{1,80})\]\(([^)\s]+)\)")  # not ![image](...)
_RENTERS_ANCHOR = re.compile(r"^\s*renters?('s)?( insurance| coverage)?\s*$", re.I)
_CONDO_ANCHOR = re.compile(
    r"^\s*condo(minium)?( unit)?( owners?)?( insurance| coverage)?\s*$", re.I
)
_RENTERS_SLUGS = {"renters", "renters-insurance", "renter", "renters-insurance-quote"}
_CONDO_SLUGS = {
    "condo",
    "condo-insurance",
    "condo-unit-owners",
    "condominium",
    "condominium-insurance",
    "condo-owners",
    "condo-owners-insurance",
}
_HO3 = re.compile(r"\bHO-?3\b")
_HO6 = re.compile(r"\bHO-?6\b")
_HO4 = re.compile(r"\bHO-?4\b")
_BACKUP = re.compile(
    r"\b(sewer|water|drain)( and drain| or drain| or sewer)?[- ]?back[- ]?up", re.I
)
_OFFERED = re.compile(
    r"\b(add|adds|adding|optional|endorsements?|available|purchase|riders?|offers?|offered)\b",
    re.I,
)
_NEGATED = re.compile(
    r"\b(not|isn't|aren't|doesn't|don't|no longer)\b[^.]{0,30}\b(available|offer|offered|sell)",
    re.I,
)
_NEW_POLICIES_NO = re.compile(
    r"\b(not|no longer|stopped|pausing|paused)\b[^.]{0,40}\b(accepting|writing|issuing|selling)"
    r"\b[^.]{0,40}\bnew\b[^.]{0,40}\b(policies|applications|business|customers)\b"
    r"[^.]{0,40}\bIllinois\b",
    re.I,
)


def own_site(url: str, domain: str) -> bool:
    """The insurer's main site only: apex or www (not agent, affinity or campaign subdomains)."""
    parsed = urlparse(url)
    return parsed.scheme == "https" and (parsed.hostname or "").lower() in (domain, f"www.{domain}")


def is_product_page(url: str, domain: str) -> bool:
    """On the insurer's main site; not educational/blog/news, an image, or another state's page."""
    if not own_site(url, domain):
        return False
    path = (urlparse(url).path or "/").lower()
    if _EDUCATIONAL.search(path) or _IMAGE.search(path):
        return False
    return not any(seg in _US_STATES for seg in path.split("/"))


def _same_domain_links(page_url: str, content: str, domain: str) -> list[tuple[str, str]]:
    """Links to the insurer's own product pages, with query strings (tracking) dropped."""
    out = []
    for anchor, href in _LINK.findall(content):
        if href.startswith("/"):
            p = urlparse(page_url)
            href = f"{p.scheme}://{p.netloc}{href}"
        href = href.split("#", 1)[0].split("?", 1)[0]
        if is_product_page(href, domain):
            out.append((anchor.strip(), href))
    return out


def _slug(href: str) -> str:
    path = urlparse(href).path.rstrip("/")
    last = path.rsplit("/", 1)[-1].lower()
    return re.sub(r"\.(html?|aspx|page)$", "", last)


def _sentences(content: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", content) if s.strip()]


def derive_products(
    pages: list[dict[str, Any]], domain: str
) -> tuple[dict[str, bool | None], list[dict[str, Any]], str]:
    """Product facts from the insurer's own pages.

    ``pages`` = Tavily extract results ``[{url, raw_content}]``. Returns
    (products, evidence sources, writes_new_policies_il). Only ``True``/``"no"`` can be set,
    each with a quoted snippet; everything else stays null/"unknown".
    """
    products: dict[str, bool | None] = dict.fromkeys(PRODUCT_KEYS)
    evidence: list[dict[str, Any]] = []
    writes_new = "unknown"

    def found(key: str, url: str, quote: str) -> None:
        if products[key] is None:
            products[key] = True
            evidence.append(
                {
                    "title": f"Insurer site: {key}",
                    "url": url,
                    "trust_level": "vetted",
                    "field": f"products.{key}",
                    "quote": quote.strip()[:240],
                }
            )

    for page in pages:
        url = str(page.get("url") or "")
        content = str(page.get("raw_content") or "")
        if not content or not is_product_page(url, domain):
            continue
        for anchor, href in _same_domain_links(url, content, domain):
            slug = _slug(href)
            if _RENTERS_ANCHOR.match(anchor) or slug in _RENTERS_SLUGS:
                found("renters", url, f"[{anchor}]({href})")
            if _CONDO_ANCHOR.match(anchor) or slug in _CONDO_SLUGS:
                found("ho6_condo", url, f"[{anchor}]({href})")
        for sentence in _sentences(content):
            if _HO3.search(sentence):
                found("ho3", url, sentence)
            if _HO6.search(sentence):
                found("ho6_condo", url, sentence)
            if _HO4.search(sentence):
                found("renters", url, sentence)
            if (
                _BACKUP.search(sentence)
                and _OFFERED.search(sentence)
                and not _NEGATED.search(sentence)
            ):
                found("sewer_backup_endorsement", url, sentence)
            if writes_new == "unknown" and _NEW_POLICIES_NO.search(sentence):
                writes_new = "no"
                evidence.append(
                    {
                        "title": "Insurer site: new policies in Illinois",
                        "url": url,
                        "trust_level": "vetted",
                        "field": "writes_new_policies_il",
                        "quote": sentence[:240],
                    }
                )
    return products, evidence, writes_new


def pick_product_urls(payload: dict[str, Any], insurer: Insurer, limit: int = 2) -> list[str]:
    """Homepage + the top product pages on the insurer's own domain from a Tavily search."""
    urls = [insurer.homepage]
    for r in payload.get("results") or []:
        url = str(r.get("url") or "")
        if url and is_product_page(url, insurer.domain) and url not in urls:
            urls.append(url)
        if len(urls) > limit:
            break
    return urls


# --------------------------------------------------------------------------- rows
@dataclass
class ProviderRow:
    line: str
    rank_by_market_share: int
    insurer_name: str
    naic_group_code: str | None
    market_share_pct: float | None
    market_share_year: int | None
    market_share_source_url: str
    writes_new_policies_il: str = "unknown"
    products: dict[str, bool | None] = field(default_factory=lambda: dict.fromkeys(PRODUCT_KEYS))
    complaint_index: float | None = None
    complaint_index_year: int | None = None
    complaint_source_url: str | None = None
    average_premium_usd: float | None = None
    average_premium_source_url: str | None = None
    official_site_url: str | None = None
    sources: list[dict[str, Any]] = field(default_factory=list)
    retrieved_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime | None = None


def build_market_share_rows(
    line: str,
    share_rows: list[ShareRow],
    source_url: str,
    source_title: str,
    year: int | None,
    now: datetime | None = None,
) -> list[ProviderRow]:
    now = now or datetime.now(UTC)
    if not host_allowed(source_url, OFFICIAL_DOMAINS):
        return []
    out = []
    for s in share_rows[:MAX_PROVIDERS]:
        ins = INSURERS.get(s.group_code)
        out.append(
            ProviderRow(
                line=line,
                rank_by_market_share=s.rank,
                insurer_name=ins.name if ins else s.naic_name,
                naic_group_code=s.group_code,
                market_share_pct=s.share_pct,
                market_share_year=year,
                market_share_source_url=source_url,
                official_site_url=ins.homepage if ins else None,
                sources=[
                    {
                        "title": source_title or "NAIC Market Share Reports",
                        "url": source_url,
                        "trust_level": "official",
                        "field": "market_share_pct",
                        "quote": f"{s.rank} {s.group_code} {s.naic_name} {s.share_pct:.2f}% "
                        f"(Illinois, {NAIC_LINE[line]}, {year})",
                    }
                ],
                retrieved_at=now,
                expires_at=now + TTL,
            )
        )
    return out


def apply_products(row: ProviderRow, pages: list[dict[str, Any]]) -> ProviderRow:
    ins = INSURERS.get(row.naic_group_code or "")
    if ins is None:
        return row
    products, evidence, writes_new = derive_products(pages, ins.domain)
    row.products = products
    row.writes_new_policies_il = writes_new
    row.sources = [*row.sources, *evidence]
    return row


# --------------------------------------------------------------------------- fetch
def tavily_search(
    client: httpx.Client,
    api_key: str,
    query: str,
    include_domains: list[str],
    max_results: int = 8,
) -> dict[str, Any]:
    resp = client.post(
        TAVILY_SEARCH_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "query": query,
            "search_depth": "advanced",
            "include_domains": include_domains,
            "max_results": max_results,
            "topic": "general",
        },
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    data["results"] = [
        r
        for r in data.get("results") or []
        if isinstance(r, dict) and host_allowed(str(r.get("url") or ""), include_domains)
    ]
    return data


def tavily_extract(
    client: httpx.Client, api_key: str, urls: list[str], allowed: list[str]
) -> list[dict[str, Any]]:
    urls = [u for u in urls if host_allowed(u, allowed)]
    if not urls:
        return []
    resp = client.post(
        TAVILY_EXTRACT_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        json={"urls": urls, "extract_depth": "advanced"},
        timeout=180,
    )
    resp.raise_for_status()
    return [
        r
        for r in resp.json().get("results") or []
        if isinstance(r, dict) and host_allowed(str(r.get("url") or ""), allowed)
    ]


def fetch_market_share(
    client: httpx.Client, api_key: str, line: str, log=None
) -> list[ProviderRow]:
    naic_line = NAIC_LINE[line]
    if naic_line is None:
        if log:
            log.info(
                f"insurance '{line}': no official separate Illinois ranking is published "
                "(NAIC reports it inside homeowners multiple peril); nothing written"
            )
        return []
    found = pick_market_share_report(
        tavily_search(client, api_key, NAIC_MSR_QUERY, list(OFFICIAL_DOMAINS))
    )
    if found is None:
        if log:
            log.warning("insurance: NAIC market share report not found; nothing written")
        return []
    url, title = found
    pages = tavily_extract(client, api_key, [url], list(OFFICIAL_DOMAINS))
    report = str(pages[0].get("raw_content") or "") if pages else ""
    share_rows = parse_state_line_table(report, "Illinois", naic_line)
    if not share_rows:
        if log:
            log.warning(
                f"insurance '{line}': Illinois table not parsed from {url}; nothing written"
            )
        return []
    return build_market_share_rows(line, share_rows, url, title, report_year(report))


def fetch_products(client: httpx.Client, api_key: str, row: ProviderRow) -> ProviderRow:
    ins = INSURERS.get(row.naic_group_code or "")
    if ins is None:
        return row
    found = tavily_search(
        client,
        api_key,
        f"{ins.name} homeowners condo renters insurance optional water backup sewer coverage",
        [ins.domain],
    )
    pages = tavily_extract(client, api_key, pick_product_urls(found, ins), [ins.domain])
    return apply_products(row, pages)


# --------------------------------------------------------------------------- write
def upsert(engine: Engine, line: str, rows: list[ProviderRow]) -> int:
    """Replace the line's directory atomically (a group that dropped out of the top 10 goes)."""
    with engine.begin() as conn:
        conn.execute(text(DDL))
        if not rows:
            return 0
        conn.execute(
            text("delete from serving.insurance_providers where line = :line"), {"line": line}
        )
        for r in rows:
            conn.execute(
                text(
                    "insert into serving.insurance_providers (line, rank_by_market_share, "
                    "insurer_name, naic_group_code, market_share_pct, market_share_year, "
                    "market_share_source_url, writes_new_policies_il, products, complaint_index, "
                    "complaint_index_year, complaint_source_url, average_premium_usd, "
                    "average_premium_source_url, official_site_url, sources, retrieved_at, "
                    "expires_at) values (:line, :rank_by_market_share, :insurer_name, "
                    ":naic_group_code, :market_share_pct, :market_share_year, "
                    ":market_share_source_url, :writes_new_policies_il, cast(:products as jsonb), "
                    ":complaint_index, :complaint_index_year, :complaint_source_url, "
                    ":average_premium_usd, :average_premium_source_url, :official_site_url, "
                    "cast(:sources as jsonb), :retrieved_at, :expires_at)"
                ),
                {
                    **r.__dict__,
                    "products": json.dumps(r.products),
                    "sources": json.dumps(r.sources),
                },
            )
    return len(rows)


def refresh(
    engine: Engine, api_key: str, lines: tuple[str, ...] = LINES, log=None
) -> dict[str, str]:
    """Fetch and upsert each line. A failing line never blocks the others; a line with no
    official ranking writes nothing (previous rows stay until they expire)."""
    status: dict[str, str] = {}
    with httpx.Client() as client:
        for line in lines:
            try:
                rows = fetch_market_share(client, api_key, line, log)
                if not rows:
                    status[line] = "no official ranked table (nothing written)"
                    upsert(engine, line, [])
                    continue
                failed = 0
                for i, row in enumerate(rows):
                    try:
                        rows[i] = fetch_products(client, api_key, row)
                    except Exception as exc:  # noqa: BLE001 — facts stay null for this insurer
                        failed += 1
                        if log:
                            log.warning(
                                f"products for '{row.insurer_name}' failed: {type(exc).__name__}"
                            )
                n = upsert(engine, line, rows)
                status[line] = f"ok ({n} providers, product lookups failed: {failed})"
            except Exception as exc:  # noqa: BLE001
                status[line] = f"error: {type(exc).__name__}"
                if log:
                    log.warning(f"insurance '{line}' failed: {type(exc).__name__}")
    return status
