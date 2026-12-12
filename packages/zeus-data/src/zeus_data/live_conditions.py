"""Live conditions (radon, air quality, alerts…) refreshed by the pipeline via Tavily.

Reads ``serving.live_conditions`` (contracts §5, ADR-0007). For each topic the most
specific scope wins: zip > community_area > citywide. Live web data is always
``degraded: true`` and ``live: true``; expired rows are flagged.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.engine import Connection

from zeus_data._common import ToolError, apply_statement_timeout, guarded, parse_json
from zeus_data.models import (
    Citation,
    DataHealth,
    LiveCondition,
    LiveConditionsResult,
    LiveLocation,
    LiveMetric,
    LiveSource,
)

TOPICS: tuple[str, ...] = (
    "radon",
    "air_quality",
    "weather_alerts",
    "flooding",
    "extreme_temperature",
    "utility_outages",
    "insurance_costs",
)
_SCOPE_RANK = {"zip": 0, "community_area": 1, "citywide": 2}
_TRUST = {"official", "vetted", "news", "web"}


def _validate(community_area_number, zip_code, topics) -> tuple[int | None, str | None, list[str]]:
    n = None
    if community_area_number is not None:
        try:
            n = int(community_area_number)
        except (TypeError, ValueError):
            raise ToolError("invalid_input", "community_area_number must be 1-77.") from None
        if not 1 <= n <= 77:
            raise ToolError("invalid_input", "community_area_number must be 1-77.")
    z = None
    if zip_code:
        z = str(zip_code).strip()[:5]
        if not (z.isdigit() and len(z) == 5 and z.startswith("606")):
            raise ToolError("invalid_input", "zip must be a 5-digit Chicago ZIP code (606xx).")
    wanted = list(dict.fromkeys(topics or TOPICS))
    bad = [t for t in wanted if t not in TOPICS]
    if bad:
        raise ToolError("invalid_input", f"Unknown topic(s): {', '.join(bad)}.")
    return n, z, wanted


@guarded
def get_live_conditions(
    conn: Connection,
    community_area_number: int | None = None,
    zip_code: str | None = None,
    topics: list[str] | None = None,
    *,
    timeout_seconds: float | None = None,
) -> LiveConditionsResult:
    """Live conditions for a place, most specific scope first, falling back to citywide."""
    n, z, wanted = _validate(community_area_number, zip_code, topics)
    apply_statement_timeout(conn, timeout_seconds)
    rows = (
        conn.execute(
            text(
                "select * from serving.live_conditions where topic = any(:topics) and ("
                "  (scope = 'citywide' and scope_key = 'chicago')"
                "  or (scope = 'community_area' and scope_key = :ca)"
                "  or (scope = 'zip' and scope_key = :zip))"
            ),
            {"topics": wanted, "ca": str(n) if n is not None else None, "zip": z},
        )
        .mappings()
        .all()
    )
    best: dict[str, dict] = {}
    for r in rows:
        cur = best.get(r["topic"])
        if cur is None or _SCOPE_RANK[r["scope"]] < _SCOPE_RANK[cur["scope"]]:
            best[r["topic"]] = dict(r)

    now = datetime.now(UTC)
    conditions: list[LiveCondition] = []
    citations: list[Citation] = []
    for topic in wanted:
        r = best.get(topic)
        if r is None:
            continue
        sources = [
            LiveSource(
                title=s.get("title") or s.get("url", ""),
                url=s["url"],
                trust_level=s.get("trust_level") if s.get("trust_level") in _TRUST else "web",
                published_at=s.get("published_at"),
            )
            for s in (parse_json(r["sources"], []) or [])
            if isinstance(s, dict) and s.get("url")
        ]
        metric = (
            LiveMetric(name=r["metric_name"], value=r["metric_value"], unit=r["metric_unit"])
            if r.get("metric_name") and r.get("metric_value") is not None
            else None
        )
        expires_at = r.get("expires_at")
        conditions.append(
            LiveCondition(
                topic=topic,
                scope=r["scope"],
                headline=r["headline"],
                summary=r["summary"],
                level=r["level"] if r["level"] in ("low", "moderate", "high") else "unknown",
                metric=metric,
                sources=sources,
                retrieved_at=r["retrieved_at"],
                expired=bool(expires_at and expires_at < now),
            )
        )
        for s in sources:
            citations.append(
                Citation(
                    dataset_key=f"live:{topic}",
                    dataset_id="tavily",
                    title=s.title,
                    url=s.url,
                    record_ids=None,
                    as_of=r["retrieved_at"],
                )
            )

    if not conditions:
        raise ToolError("not_found", "No live conditions are available for this place yet.")

    name = None
    # Optional enrichment: skip (don't fail) if the area table isn't built yet.
    if n is not None and conn.execute(text("select to_regclass('serving.area_profile')")).scalar():
        name = conn.execute(
            text(
                "select community_area_name from serving.area_profile "
                "where community_area_number = :n"
            ),
            {"n": n},
        ).scalar()
    newest = max(c.retrieved_at for c in conditions)
    any_expired = any(c.expired for c in conditions)
    return LiveConditionsResult(
        location=LiveLocation(community_area_number=n, community_area_name=name, zip=z),
        conditions=conditions,
        citations=citations,
        data_health=[
            DataHealth(
                dataset_key="live_conditions",
                status="stale" if any_expired else "fresh",
                last_ingested_at=newest,
            )
        ],
        degraded=True,  # live web data is never treated as verified (contracts §5)
    )
