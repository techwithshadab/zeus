"""Live conditions via Tavily → ``serving.live_conditions`` (contracts §5, ADR-0007).

Two kinds of source:

* **NWS alerts API** (official, structured) for weather_alerts, extreme_temperature
  and flooding → exact levels from active alert types for Cook County (ILC031).
* **IEMA radon** (official ArcGIS feature service) → exact per-ZIP aggregates via
  server-side statistics only (count, mean pCi/L, share ≥ 4 pCi/L). Individual test
  records (which include addresses) are never downloaded. ZIPs with < 20 tests are
  suppressed. Level stays ``unknown`` by design: IEMA states the data must not be used
  to decide whether a home needs testing; every home should be tested.
* **AirNow** (official keyless reporting-area file, Illinois EPA) → exact current AQI
  and category for Chicago → level from the AQI category.
* **Tavily** (Search with official-domain allowlists) for utility_outages and
  insurance_costs → cited summaries. Their ``level`` is ALWAYS ``unknown``: risk
  ratings are never parsed out of free web text (a test run showed that is unsafe).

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
    time_range: str | None = None  # Tavily recency filter: day | week | month | year
    # Official page to point to when nothing recent is found (fast topics must not keep stale rows)
    fallback_url: str | None = None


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
            time_range="day",
            fallback_url="https://www.comed.com/outages/check-outage-status",
        ),
        Topic(
            "insurance_costs",
            "Illinois average homeowners insurance premium and average renters insurance premium",
            ("insurance.illinois.gov", "naic.org", "content.naic.org", "iii.org"),
            timedelta(days=35),
            "Typical insurance costs (averages, not quotes)",
            fast=False,
            time_range="year",
        ),
    )
}

_OFFICIAL = (".gov", "iema.illinois.gov", "naic.org", "mwrd.org")
_VETTED = ("iii.org",)
_NEWS = ("chicagotribune.com", "suntimes.com", "wbez.org")


def trust_for(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if any(host == d or host.endswith(d) for d in _OFFICIAL):
        return "official"
    if any(host == d or host.endswith("." + d) for d in _NEWS):
        return "news"
    if host.endswith(("comed.com", "peoplesgasdelivery.com")) or host.endswith(_VETTED):
        return "vetted"
    return "web"


# --------------------------------------------------------------------------- IEMA radon
IEMA_RADON_QUERY = (
    "https://services2.arcgis.com/QUAsjBqieHEMNnZW/arcgis/rest/services/"
    "Radon_Full/FeatureServer/0/query"
)
IEMA_RADON_PAGE = "https://iema.illinois.gov/nrs/radon/radonillinois.html"
IEMA_RADON_MAP = "https://ilema.maps.arcgis.com/apps/dashboards/93e4f4824a4046b48d1f35b7226069a8"
RADON_MIN_TESTS = 20
RADON_ACTION_LEVEL = 4.0  # pCi/L (EPA action level)
_CHICAGO_ZIP_WHERE = (
    "cZip5 >= 60601 AND cZip5 <= 60661 AND lValidTest = 1 AND Results_DBL IS NOT NULL"
)


def _zip_stats(client: httpx.Client, where: str) -> dict[int, dict[str, float]]:
    """Server-side aggregate statistics grouped by ZIP. Never returns individual records."""
    resp = client.get(
        IEMA_RADON_QUERY,
        params={
            "where": where,
            "groupByFieldsForStatistics": "cZip5",
            "outStatistics": json.dumps(
                [
                    {
                        "statisticType": "count",
                        "onStatisticField": "OBJECTID",
                        "outStatisticFieldName": "n",
                    },
                    {
                        "statisticType": "avg",
                        "onStatisticField": "Results_DBL",
                        "outStatisticFieldName": "mean",
                    },
                ]
            ),
            "returnGeometry": "false",
            "f": "json",
        },
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    if "error" in data:
        raise RuntimeError(f"IEMA query error: {data['error'].get('message')}")
    return {
        int(f["attributes"]["cZip5"]): {"n": f["attributes"]["n"], "mean": f["attributes"]["mean"]}
        for f in data.get("features", [])
        if f.get("attributes", {}).get("cZip5")
    }


def build_radon_rows(
    totals: dict[int, dict[str, float]],
    high: dict[int, dict[str, float]],
    now: datetime | None = None,
) -> list[Row]:
    """Per-ZIP rows (suppressed below RADON_MIN_TESTS) plus a citywide row."""
    now = now or datetime.now(UTC)
    topic = TOPICS["radon"]
    sources = [
        {
            "title": "IEMA — Radon in Illinois",
            "url": IEMA_RADON_PAGE,
            "trust_level": "official",
            "published_at": None,
        },
        {
            "title": "IEMA interactive radon map by county or ZIP",
            "url": IEMA_RADON_MAP,
            "trust_level": "official",
            "published_at": None,
        },
    ]
    advice = (
        "Radon varies from house to house, even next door; the only way to know your home's "
        "level is to test it."
    )

    def row(scope: str, key: str, n: float, mean: float, k: float, place: str) -> Row:
        share = round(100.0 * k / n, 1)
        return Row(
            topic="radon",
            headline=topic.headline,
            summary=(
                f"In {place}, {share}% of {int(n):,} professional radon tests reported to IEMA "
                f"were at or above the EPA action level of {RADON_ACTION_LEVEL:g} pCi/L "
                f"(average {mean:.1f} pCi/L). {advice}"
            ),
            level="unknown",  # by design — see module docstring
            metric_name=f"share of tests at or above {RADON_ACTION_LEVEL:g} pCi/L",
            metric_value=share,
            metric_unit="percent",
            sources=sources,
            retrieved_at=now,
            expires_at=now + topic.ttl,
            scope=scope,
            scope_key=key,
        )

    rows: list[Row] = []
    for z, t in sorted(totals.items()):
        if t["n"] >= RADON_MIN_TESTS:
            rows.append(
                row("zip", str(z), t["n"], t["mean"], high.get(z, {}).get("n", 0), f"ZIP {z}")
            )
    n_all = sum(t["n"] for t in totals.values())
    if n_all:
        mean_all = sum(t["n"] * t["mean"] for t in totals.values()) / n_all
        k_all = sum(h["n"] for h in high.values())
        rows.append(row("citywide", "chicago", n_all, mean_all, k_all, "Chicago ZIP codes overall"))
    return rows


def fetch_radon_rows(client: httpx.Client) -> list[Row]:
    totals = _zip_stats(client, _CHICAGO_ZIP_WHERE)
    high = _zip_stats(client, f"{_CHICAGO_ZIP_WHERE} AND Results_DBL >= {RADON_ACTION_LEVEL}")
    return build_radon_rows(totals, high)


# --------------------------------------------------------------------------- AirNow AQI
AIRNOW_REPORTING_AREA_FILE = "https://files.airnowtech.org/airnow/today/reportingarea.dat"
AIRNOW_CHICAGO_PAGE = "https://www.airnow.gov/?city=Chicago&state=IL&country=USA"
_AQI_LEVEL = {
    "good": "low",
    "moderate": "moderate",
    "unhealthy for sensitive groups": "high",
    "unhealthy": "high",
    "very unhealthy": "high",
    "hazardous": "high",
}


def build_aqi_row(dat: str, now: datetime | None = None) -> Row | None:
    """Parse AirNow's reporting-area file: latest observed primary pollutant for Chicago, IL."""
    obs, forecast = None, None
    for line in dat.splitlines():
        f = line.split("|")
        if len(f) < 17 or f[7] != "Chicago" or f[8] != "IL":
            continue
        data_type, primary = f[5], f[6]
        if data_type == "O" and primary == "Y" and f[12].strip().isdigit():
            obs = f
        elif data_type == "F" and primary == "Y" and forecast is None and f[4] == "1":
            forecast = f  # tomorrow's forecast for the primary pollutant
    if obs is None:
        return None
    now = now or datetime.now(UTC)
    aqi, category, param = int(obs[12]), obs[13], obs[11]
    when = f"{obs[1]} {obs[2]} {obs[3]}".strip()
    summary = f"Air quality in Chicago is {category} (AQI {aqi}, {param}) as of {when}."
    if forecast is not None and forecast[13]:
        summary += f" Tomorrow's forecast: {forecast[13]}."
    return Row(
        topic="air_quality",
        headline=TOPICS["air_quality"].headline,
        summary=summary,
        level=_AQI_LEVEL.get(category.strip().lower(), "unknown"),
        metric_name=f"AQI ({param})",
        metric_value=float(aqi),
        metric_unit="AQI",
        sources=[
            {
                "title": f"AirNow — Chicago (data: {obs[16] or 'AirNow'})",
                "url": AIRNOW_CHICAGO_PAGE,
                "trust_level": "official",
                "published_at": None,
            }
        ],
        retrieved_at=now,
        expires_at=now + TOPICS["air_quality"].ttl,
    )


def fetch_aqi_row(client: httpx.Client) -> Row | None:
    resp = client.get(AIRNOW_REPORTING_AREA_FILE, timeout=60)
    resp.raise_for_status()
    return build_aqi_row(resp.text)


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
            **({"time_range": topic.time_range} if topic.time_range else {}),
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
                if key == "radon":
                    radon_rows = fetch_radon_rows(client)
                    rows.extend(radon_rows)
                    status[key] = f"ok ({len(radon_rows)} rows, IEMA)"
                    continue
                if key == "air_quality":
                    row = fetch_aqi_row(client)
                    if row is not None:
                        rows.append(row)
                        status[key] = f"ok ({row.level}, AQI {row.metric_value:g})"
                    else:
                        status[key] = "no Chicago observation"
                    continue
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
                if topic.fast and topic.fallback_url:
                    # Replace any older row: stale "current" news is worse than no news.
                    now = datetime.now(UTC)
                    rows.append(
                        Row(
                            topic=key,
                            headline=topic.headline,
                            summary="No recent reports found from official sources. "
                            "Check the utility's live outage map.",
                            level="unknown",
                            metric_name=None,
                            metric_value=None,
                            metric_unit=None,
                            sources=[
                                {
                                    "title": "Official outage map",
                                    "url": topic.fallback_url,
                                    "trust_level": "vetted",
                                    "published_at": None,
                                }
                            ],
                            retrieved_at=now,
                            expires_at=now + topic.ttl,
                        )
                    )
                    status[key] = "no recent reports (fallback row)"
                else:
                    status[key] = "no allowed sources (previous row kept until it expires)"
                continue
            rows.append(row)
            status[key] = f"ok ({row.level})"
    upsert(engine, rows)
    return status
