"""Live conditions via Tavily → ``serving.live_conditions`` (contracts §5, ADR-0007).

Two kinds of source:

* **NWS alerts API** (official, structured) for weather_alerts, extreme_temperature
  and flooding → exact levels from active alert types for Cook County (ILC031).
* **Tavily** (Search + Extract with per-topic official-domain allowlists) for
  radon, air_quality, utility_outages and insurance_costs → cited summaries and
  sources. Their ``level`` is ALWAYS ``unknown``: risk ratings are never parsed out
  of free web text (a test run showed that is unsafe — e.g. an unrelated percentage
  read as a radon rate). Structured APIs for these are future work (ADR-0007).

v1 scope: citywide rows (Chicago / Cook County). Per-ZIP radon and per-area
rows are future work (the table and the reader already support them).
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

DDL = """
create table if not exists serving.live_conditions (
    scope text not null check (scope in ('community_area', 'zip', 'citywide')),
    scope_key text not null,
    topic text not null,
    headline text not null,
    summary text not null,
    level text not null check (level in ('low', 'moderate', 'high', 'unknown')),
    metric_name text,
    metric_value float8,
    metric_unit text,
    sources jsonb not null default '[]',
    retrieved_at timestamptz not null,
    expires_at timestamptz,
    primary key (scope, scope_key, topic)
)
"""


@dataclass(frozen=True)
class Topic:
    key: str
    query: str
    include_domains: tuple[str, ...]
    ttl: timedelta
    headline: str
    fast: bool  # True → refreshed by the frequent schedule


TOPICS: dict[str, Topic] = {
    t.key: t
    for t in (
        Topic(
            "radon",
            "Cook County Illinois residential radon test results percent above 4 pCi/L",
            ("iema.illinois.gov", "epa.gov", "idph.illinois.gov"),
            timedelta(days=35),
            "Radon",
            fast=False,
        ),
        Topic(
            "air_quality",
            "Chicago current air quality index AQI today",
            ("airnow.gov", "epa.gov"),
            timedelta(hours=2),
            "Air quality",
            fast=True,
        ),
        Topic(
            "weather_alerts",
            "National Weather Service active alerts Cook County Illinois Chicago",
            ("weather.gov",),
            timedelta(minutes=45),
            "Weather alerts",
            fast=True,
        ),
        Topic(
            "flooding",
            "Chicago flood warning basement flooding sewer backup current",
            ("weather.gov", "chicago.gov", "mwrd.org"),
            timedelta(days=1),
            "Flooding",
            fast=False,
        ),
        Topic(
            "extreme_temperature",
            "Chicago heat advisory OR wind chill advisory OR extreme cold warning",
            ("weather.gov", "chicago.gov"),
            timedelta(hours=2),
            "Heat and cold",
            fast=True,
        ),
        Topic(
            "utility_outages",
            "ComEd power outage Chicago current",
            ("comed.com", "peoplesgasdelivery.com"),
            timedelta(minutes=45),
            "Utility outages",
            fast=True,
        ),
        Topic(
            "insurance_costs",
            "average homeowners and renters insurance cost Chicago Illinois",
            ("insurance.illinois.gov", "naic.org", "chicagotribune.com", "suntimes.com"),
            timedelta(days=35),
            "Typical insurance costs (averages, not quotes)",
            fast=False,
        ),
    )
}

_OFFICIAL = (".gov", "iema.illinois.gov", "naic.org", "mwrd.org")
_NEWS = ("chicagotribune.com", "suntimes.com", "wbez.org")


def trust_for(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if any(host == d or host.endswith(d) for d in _OFFICIAL):
        return "official"
    if any(host == d or host.endswith("." + d) for d in _NEWS):
        return "news"
    if host.endswith(("comed.com", "peoplesgasdelivery.com")):
        return "vetted"
    return "web"


# --------------------------------------------------------------------------- levels
NWS_ALERTS_URL = "https://api.weather.gov/alerts/active"
NWS_ZONE = "ILC031"  # Cook County, IL
NWS_TOPICS = {
    "weather_alerts": None,  # every active alert
    "extreme_temperature": re.compile(r"heat|cold|wind chill|freeze|frost", re.I),
    "flooding": re.compile(r"flood", re.I),
}


@dataclass
class Normalized:
    level: str = "unknown"
    metric_name: str | None = None
    metric_value: float | None = None
    metric_unit: str | None = None


def nws_level(events: list[str]) -> str:
    """Official alert types → level. No active alerts → low."""
    joined = " ".join(events).lower()
    if "warning" in joined or "emergency" in joined:
        return "high"
    if "advisory" in joined or "watch" in joined or "statement" in joined:
        return "moderate"
    return "low"


def build_nws_row(topic: Topic, payload: dict[str, Any], now: datetime | None = None) -> Row:
    pattern = NWS_TOPICS[topic.key]
    props = [
        f.get("properties") or {} for f in payload.get("features") or [] if isinstance(f, dict)
    ]
    props = [p for p in props if pattern is None or pattern.search(str(p.get("event") or ""))]
    now = now or datetime.now(UTC)
    events = [str(p.get("event") or "") for p in props]
    if props:
        summary = " · ".join(str(p.get("headline") or p.get("event") or "") for p in props[:3])
        sources = [
            {
                "title": str(p.get("event") or "NWS alert"),
                "url": str(p.get("@id") or p.get("id") or "https://alerts.weather.gov"),
                "trust_level": "official",
                "published_at": p.get("sent"),
            }
            for p in props[:5]
        ]
    else:
        summary = "No active National Weather Service alerts of this type for Cook County."
        sources = [
            {
                "title": "NWS active alerts — Cook County, IL",
                "url": f"https://alerts.weather.gov/search?zone={NWS_ZONE}",
                "trust_level": "official",
                "published_at": None,
            }
        ]
    return Row(
        topic=topic.key,
        headline=topic.headline,
        summary=summary[:700],
        level=nws_level(events),
        metric_name=None,
        metric_value=None,
        metric_unit=None,
        sources=sources,
        retrieved_at=now,
        expires_at=now + topic.ttl,
    )


def fetch_nws(client: httpx.Client) -> dict[str, Any]:
    resp = client.get(
        NWS_ALERTS_URL,
        params={"zone": NWS_ZONE},
        headers={"User-Agent": "zeus-civic-assistant", "Accept": "application/geo+json"},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


# --------------------------------------------------------------------------- fetch + build
@dataclass
class Row:
    topic: str
    headline: str
    summary: str
    level: str
    metric_name: str | None
    metric_value: float | None
    metric_unit: str | None
    sources: list[dict[str, Any]] = field(default_factory=list)
    retrieved_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime | None = None
    scope: str = "citywide"
    scope_key: str = "chicago"


def build_row(topic: Topic, payload: dict[str, Any], now: datetime | None = None) -> Row | None:
    """Turn a Tavily /search response into a row. Returns None if nothing usable came back."""
    results = [r for r in payload.get("results") or [] if isinstance(r, dict) and r.get("url")]
    allowed = tuple(topic.include_domains)
    results = [
        r
        for r in results
        if (urlparse(r["url"]).hostname or "").lower().endswith(allowed)  # enforce allowlist
    ][:5]
    if not results:
        return None
    answer = (payload.get("answer") or "").strip()
    norm = Normalized()  # Tavily topics: level is always "unknown" (see module docstring)
    summary = answer or str(results[0].get("content") or "")
    now = now or datetime.now(UTC)
    return Row(
        topic=topic.key,
        headline=topic.headline,
        summary=summary[:700],
        level=norm.level,
        metric_name=norm.metric_name,
        metric_value=norm.metric_value,
        metric_unit=norm.metric_unit,
        sources=[
            {
                "title": str(r.get("title") or r["url"])[:200],
                "url": r["url"],
                "trust_level": trust_for(r["url"]),
                "published_at": r.get("published_date"),
            }
            for r in results
        ],
        retrieved_at=now,
        expires_at=now + topic.ttl,
    )


def fetch(topic: Topic, api_key: str, client: httpx.Client) -> dict[str, Any]:
    resp = client.post(
        TAVILY_SEARCH_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "query": topic.query,
            "search_depth": "advanced",
            "include_domains": list(topic.include_domains),
            "include_answer": "basic",
            "max_results": 5,
            "topic": "general",
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def upsert(engine: Engine, rows: list[Row]) -> int:
    with engine.begin() as conn:
        conn.execute(text(DDL))
        for r in rows:
            conn.execute(
                text(
                    "insert into serving.live_conditions (scope, scope_key, topic, headline, "
                    "summary, level, metric_name, metric_value, metric_unit, sources, "
                    "retrieved_at, expires_at) values (:scope, :scope_key, :topic, :headline, "
                    ":summary, :level, :metric_name, :metric_value, :metric_unit, "
                    "cast(:sources as jsonb), :retrieved_at, :expires_at) "
                    "on conflict (scope, scope_key, topic) do update set "
                    "headline = excluded.headline, summary = excluded.summary, "
                    "level = excluded.level, metric_name = excluded.metric_name, "
                    "metric_value = excluded.metric_value, metric_unit = excluded.metric_unit, "
                    "sources = excluded.sources, retrieved_at = excluded.retrieved_at, "
                    "expires_at = excluded.expires_at"
                ),
                {**r.__dict__, "sources": json.dumps(r.sources)},
            )
    return len(rows)


def refresh(engine: Engine, api_key: str, topic_keys: list[str], log=None) -> dict[str, str]:
    """Fetch and upsert the given topics. One failing topic never blocks the others."""
    status: dict[str, str] = {}
    rows: list[Row] = []
    nws_payload: dict[str, Any] | None = None
    with httpx.Client() as client:
        for key in topic_keys:
            topic = TOPICS[key]
            try:
                if key in NWS_TOPICS:
                    if nws_payload is None:
                        nws_payload = fetch_nws(client)
                    row = build_nws_row(topic, nws_payload)
                else:
                    row = build_row(topic, fetch(topic, api_key, client))
            except Exception as exc:  # noqa: BLE001 — keep the previous row; it will expire
                status[key] = f"error: {type(exc).__name__}"
                if log:
                    log.warning(f"live condition '{key}' failed: {type(exc).__name__}")
                continue
            if row is None:
                status[key] = "no allowed sources"
                continue
            rows.append(row)
            status[key] = f"ok ({row.level})"
    upsert(engine, rows)
    return status
