"""Area Profile and (only when asked) Community-Area crime facts."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.engine import Connection

from zeus_data import registry
from zeus_data._common import (
    ToolError,
    apply_statement_timeout,
    as_of_for,
    citation,
    guarded,
    is_degraded,
    load_health,
    parse_json,
)
from zeus_data.models import (
    AreaCrimeFactsResult,
    AreaProfile,
    AreaProfileResult,
    CitywideMetric,
    CrimeFactRow,
)
from zeus_data.modes import data_mode

COMMUNITY_AREA_RANGE = range(1, 78)

DEFAULT_REPORTING_CAVEAT = (
    "311 volume reflects how often residents report problems, not only the conditions themselves."
)

#: Fixed text, shown with every crime answer (D3). Do not paraphrase in code.
CRIME_CAVEAT = (
    "These are incidents reported to and recorded by the Chicago Police Department, counted "
    "for the whole Community Area. They do not include unreported crime, can change as records "
    "are updated, and say nothing about any particular block, building or person. Zeus does "
    "not rank, compare or label areas as safe or unsafe."
)

_PROFILE_NUMERIC_FIELDS = (
    "buildings_count",
    "violations_open_per_100_buildings",
    "permits_new_construction_12m",
    "sr311_water_in_basement_12m",
    "affordable_developments",
    "affordable_units",
)


def _check_area(number: int) -> int:
    try:
        n = int(number)
    except (TypeError, ValueError):
        raise ToolError("invalid_input", "community_area_number must be 1-77.") from None
    if n not in COMMUNITY_AREA_RANGE:
        raise ToolError("invalid_input", "community_area_number must be 1-77.")
    return n


def _context_field(metric: str) -> str | None:
    """A citywide metric contextualizes the profile field it equals or is prefixed by."""
    for field in sorted(_PROFILE_NUMERIC_FIELDS, key=len, reverse=True):
        if metric == field or metric.startswith(field + "_"):
            return field
    return None


@data_mode("get_area_profile")
@guarded
def get_area_profile(
    conn: Connection, community_area_number: int, *, timeout_seconds: float | None = None
) -> AreaProfileResult:
    """The Area Profile for one Community Area plus citywide figures for context (no ranking)."""
    n = _check_area(community_area_number)
    apply_statement_timeout(conn, timeout_seconds)
    row = (
        conn.execute(
            text("select * from serving.area_profile where community_area_number = :n"), {"n": n}
        )
        .mappings()
        .first()
    )
    if row is None:
        raise ToolError("not_found", f"No area profile for Community Area {n} yet.")

    freshness = parse_json(row["source_freshness"], {}) or {}
    profile = AreaProfile(
        community_area_number=row["community_area_number"],
        community_area_name=row["community_area_name"],
        buildings_count=row["buildings_count"],
        violations_open_per_100_buildings=row["violations_open_per_100_buildings"],
        permits_new_construction_12m=row["permits_new_construction_12m"],
        sr311_12m_top_types=(parse_json(row["sr311_12m_top_types"], []) or [])[:10],
        sr311_water_in_basement_12m=row["sr311_water_in_basement_12m"],
        affordable_developments=row["affordable_developments"],
        affordable_units=row["affordable_units"],
        reporting_caveat=row["reporting_caveat"] or DEFAULT_REPORTING_CAVEAT,
        source_freshness=freshness,
        data_as_of=row["data_as_of"],
    )

    context: list[CitywideMetric] = []
    for m in conn.execute(
        text("select metric, value, unit, data_as_of from serving.citywide_summary order by metric")
    ).mappings():
        field = _context_field(m["metric"])
        if field is not None:
            context.append(
                CitywideMetric(
                    metric=m["metric"],
                    value=m["value"],
                    unit=m["unit"],
                    context_for=field,
                    data_as_of=m["data_as_of"],
                )
            )

    required = registry.REQUIRED["get_area_profile"]
    health = load_health(conn, required)
    return AreaProfileResult(
        profile=profile,
        citywide_context=context,
        citations=[citation(k, as_of=as_of_for(k, health, freshness)) for k in required],
        data_health=health,
        degraded=is_degraded(health),
    )


@data_mode("get_area_crime_facts")
@guarded
def get_area_crime_facts(
    conn: Connection, community_area_number: int, *, timeout_seconds: float | None = None
) -> AreaCrimeFactsResult:
    """Yearly reported-incident counts by broad category for ONE Community Area."""
    n = _check_area(community_area_number)
    apply_statement_timeout(conn, timeout_seconds)
    rows = list(
        conn.execute(
            text(
                "select year, category, incidents from serving.area_crime_facts "
                "where community_area_number = :n order by year desc, category"
            ),
            {"n": n},
        ).mappings()
    )
    if not rows:
        raise ToolError("not_found", f"No crime facts for Community Area {n}.")
    current_year = datetime.now(UTC).year
    required = registry.REQUIRED["get_area_crime_facts"]
    health = load_health(conn, required)
    return AreaCrimeFactsResult(
        community_area_number=n,
        rows=[
            CrimeFactRow(
                year=r["year"],
                category=r["category"],
                incidents=r["incidents"],
                is_year_to_date=r["year"] >= current_year,
            )
            for r in rows
        ],
        caveat=CRIME_CAVEAT,
        cpd_data_url=registry.get("chi_crimes").page_url,
        citations=[citation(k, as_of=as_of_for(k, health)) for k in required],
        data_health=health,
        degraded=is_degraded(health),
    )
