"""Live ``get_area_profile`` and ``get_area_crime_facts`` from server-side SoQL aggregates.

Fair-housing rules are unchanged (D3): the same fields for every area, citywide figures for
context only (medians / citywide rates, never ranks), and the 311 reporting caveat.
"""

from __future__ import annotations

import statistics
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from zeus_data import registry
from zeus_data._common import guarded
from zeus_data.area import CRIME_CAVEAT, DEFAULT_REPORTING_CAVEAT, _check_area, _context_field
from zeus_data.crime_categories import crime_category
from zeus_data.models import (
    AreaCrimeFactsResult,
    AreaProfile,
    AreaProfileResult,
    CitywideMetric,
    CrimeFactRow,
    Sr311TypeCount,
)
from zeus_data.realtime.client import (
    DEFAULT_TIMEOUT_SECONDS,
    Deadline,
    cached_query,
    lit,
    now,
    parallel,
    query,
    ttl_cached,
)
from zeus_data.realtime.common import live_citations, live_health, to_float, to_int, unwrap

PROFILE_KEYS = registry.REQUIRED["get_area_profile"]
CRIME_KEYS = registry.REQUIRED["get_area_crime_facts"]
WATER_IN_BASEMENT = "Water in Basement Complaint"
NEW_CONSTRUCTION = "PERMIT - NEW CONSTRUCTION"
ALL_AREAS = range(1, 78)


def _cq(key: str, deadline: Deadline, **params: str | int) -> list[dict[str, Any]]:
    return cached_query(
        key, tuple(sorted(params.items())), timeout_seconds=max(0.1, deadline.remaining())
    )


def _q(key: str, deadline: Deadline, **params: str | int) -> list[dict[str, Any]]:
    return query(registry.get(key), params, deadline)


def _n(rows: list[dict[str, Any]], field: str = "n") -> int:
    return (to_int(rows[0].get(field)) or 0) if rows else 0


def _latest_universe_year(deadline: Deadline) -> str:
    rows = _cq("cc_parcel_universe", deadline, select="max(year) as y")
    year = rows[0].get("y") if rows else None
    if not year:
        raise ValueError("no Assessor year")
    return str(year)


def _region_id(n: int, deadline: Deadline) -> str | None:
    """``:@computed_region_vrxf_vc4k`` feature id of Community Area ``n``."""
    region = registry.COMPUTED_REGIONS["community_areas"]
    rows = _cq(region.key, deadline, select="_feature_id, area_numbe", limit=100)
    for r in rows:
        if to_int(r.get("area_numbe")) == n:
            return str(r.get("_feature_id"))
    return None


def _windows() -> dict[str, str]:
    today = now().date()
    sr_end = today - timedelta(days=30)
    return {
        "sr_start": sr_end.replace(year=sr_end.year - 1).isoformat()
        if not (sr_end.month == 2 and sr_end.day == 29)
        else (sr_end - timedelta(days=365)).isoformat(),
        "sr_end": sr_end.isoformat(),
        "permits_start": (today - timedelta(days=365)).isoformat(),
    }


def _median_by_area(rows: list[dict[str, Any]], area_field: str, value_field: str) -> float:
    by_area = {to_int(r.get(area_field)): to_float(r.get(value_field)) or 0.0 for r in rows}
    return float(statistics.median(by_area.get(a, 0.0) or 0.0 for a in ALL_AREAS))


@ttl_cached
@guarded
def get_area_profile_live(
    community_area_number: int, *, timeout_seconds: float | None = None
) -> AreaProfileResult:
    """Live twin of :func:`zeus_data.area.get_area_profile` (same output model)."""
    n = _check_area(community_area_number)
    deadline = Deadline(timeout_seconds)
    w = _windows()
    sr_window = f"created_date >= {lit(w['sr_start'])} AND created_date < {lit(w['sr_end'])}"
    nc_window = f"permit_type={lit(NEW_CONSTRUCTION)} AND issue_date >= {lit(w['permits_start'])}"
    ca = lit(str(n))

    def buildings(scope: str) -> int:
        year = _latest_universe_year(deadline)
        return _n(
            _cq(
                "cc_parcel_universe",
                deadline,
                select="count(distinct pin10) as n",
                where=f"{scope} AND year={lit(year)}",
            )
        )

    def open_violations_area() -> int | None:
        rid = _region_id(n, deadline)
        if rid is None:
            return None
        return _n(
            _q(
                "chi_building_violations",
                deadline,
                select="count(*) as n",
                where=f"violation_status='OPEN' AND :@computed_region_vrxf_vc4k={lit(rid)}",
            )
        )

    tasks: dict[str, Callable[[], Any]] = {
        "name": lambda: _cq(
            "chi_community_areas", deadline, select="community", where=f"area_numbe={ca}"
        ),
        "sr_top": lambda: _q(
            "chi_311",
            deadline,
            select="sr_type, count(*) as n",
            where=f"community_area={ca} AND {sr_window}",
            group="sr_type",
            order="n DESC, sr_type",
            limit=10,
        ),
        "wib": lambda: _q(
            "chi_311",
            deadline,
            select="count(*) as n",
            where=f"community_area={ca} AND sr_type={lit(WATER_IN_BASEMENT)} AND {sr_window}",
        ),
        "permits_nc": lambda: _q(
            "chi_building_permits",
            deadline,
            select="count(*) as n",
            where=f"community_area={ca} AND {nc_window}",
        ),
        "affordable": lambda: _q(
            "chi_affordable_rental",
            deadline,
            select="count(*) as n, sum(units) as units",
            where=f"community_area_number={ca}",
        ),
        "buildings": lambda: buildings(f"chicago_community_area_num={ca}"),
        "violations_open": open_violations_area,
        # citywide context (cached across areas)
        "city_wib": lambda: _cq(
            "chi_311",
            deadline,
            select="community_area, count(*) as n",
            where=f"sr_type={lit(WATER_IN_BASEMENT)} AND {sr_window}",
            group="community_area",
        ),
        "city_nc": lambda: _cq(
            "chi_building_permits",
            deadline,
            select="community_area, count(*) as n",
            where=nc_window,
            group="community_area",
        ),
        "city_affordable": lambda: _cq(
            "chi_affordable_rental",
            deadline,
            select="community_area_number, sum(units) as units",
            group="community_area_number",
        ),
        "city_violations_open": lambda: _cq(
            "chi_building_violations",
            deadline,
            select="count(*) as n",
            where="violation_status='OPEN'",
        ),
        "city_buildings": lambda: buildings("chicago_community_area_num IS NOT NULL"),
    }
    got = parallel(tasks, deadline)
    failed: set[str] = set()
    dataset_of = {
        "name": "chi_community_areas",
        "sr_top": "chi_311",
        "wib": "chi_311",
        "permits_nc": "chi_building_permits",
        "affordable": "chi_affordable_rental",
        "buildings": "cc_parcel_universe",
        "violations_open": "chi_building_violations",
    }

    def ok(name: str) -> Any:
        v = got[name]
        if isinstance(v, BaseException):
            if name in dataset_of:
                failed.add(dataset_of[name])
            return None
        return v

    if all(isinstance(got[k], BaseException) for k in dataset_of):
        unwrap(got["sr_top"])

    name_rows = ok("name") or []
    affordable = ok("affordable")
    buildings_count = ok("buildings")
    violations_open = ok("violations_open")
    per_100 = None
    if buildings_count and violations_open is not None:
        per_100 = round(violations_open / buildings_count * 100, 1)
    sr_top = ok("sr_top")
    wib = ok("wib")
    permits_nc = ok("permits_nc")
    stamp = now()

    profile = AreaProfile(
        community_area_number=n,
        community_area_name=(str(name_rows[0]["community"]).upper() if name_rows else None),
        buildings_count=buildings_count or None,
        violations_open_per_100_buildings=per_100,
        permits_new_construction_12m=None if permits_nc is None else _n(permits_nc),
        sr311_12m_top_types=[
            Sr311TypeCount(sr_type=str(r["sr_type"]), count=to_int(r.get("n")) or 0)
            for r in (sr_top or [])
            if r.get("sr_type")
        ],
        sr311_water_in_basement_12m=None if wib is None else _n(wib),
        affordable_developments=None if affordable is None else _n(affordable),
        affordable_units=None if affordable is None else _n(affordable, "units"),
        reporting_caveat=DEFAULT_REPORTING_CAVEAT,
        source_freshness={k: stamp.isoformat() for k in PROFILE_KEYS if k not in failed},
        data_as_of=stamp,
    )

    context: list[CitywideMetric] = []

    def add(metric: str, value: float | None, unit: str) -> None:
        field = _context_field(metric)
        if field is not None and value is not None:
            context.append(
                CitywideMetric(
                    metric=metric, value=value, unit=unit, context_for=field, data_as_of=stamp
                )
            )

    city_open, city_bldg = ok("city_violations_open"), ok("city_buildings")
    if city_open is not None and city_bldg:
        add(
            "violations_open_per_100_buildings",
            round(_n(city_open) / city_bldg * 100, 1),
            "violations per 100 buildings",
        )
    if (rows := ok("city_wib")) is not None:
        add(
            "sr311_water_in_basement_12m_per_area_median",
            _median_by_area(rows, "community_area", "n"),
            "requests",
        )
    if (rows := ok("city_nc")) is not None:
        add(
            "permits_new_construction_12m_per_area_median",
            _median_by_area(rows, "community_area", "n"),
            "permits",
        )
    if (rows := ok("city_affordable")) is not None:
        add(
            "affordable_units_per_area_median",
            _median_by_area(rows, "community_area_number", "units"),
            "units",
        )
    context.sort(key=lambda m: m.metric)

    return AreaProfileResult(
        profile=profile,
        citywide_context=context,
        citations=live_citations(PROFILE_KEYS, as_of=stamp),
        data_health=live_health(PROFILE_KEYS, failed),
        degraded=bool(failed),
        source_mode="live",
    )


@ttl_cached
@guarded
def get_area_crime_facts_live(
    community_area_number: int, *, timeout_seconds: float | None = None
) -> AreaCrimeFactsResult:
    """Live twin of :func:`zeus_data.area.get_area_crime_facts`: last 5 full years + YTD."""
    n = _check_area(community_area_number)
    deadline = Deadline(timeout_seconds)
    current_year = now().year
    first_year = current_year - 5
    rows = _q(
        "chi_crimes",
        deadline,
        select="year, primary_type, count(*) as n",
        where=f"community_area={lit(str(n))} AND year >= {first_year}",
        group="year, primary_type",
        limit=5000,
    )
    totals: dict[tuple[int, str], int] = {
        (y, c): 0
        for y in range(first_year, current_year + 1)
        for c in ("violent", "property", "other")
    }
    for r in rows:
        year = to_int(r.get("year"))
        if year is None or year < first_year or year > current_year:
            continue
        key = (year, crime_category(r.get("primary_type")))
        totals[key] += to_int(r.get("n")) or 0
    stamp = now()
    return AreaCrimeFactsResult(
        community_area_number=n,
        rows=[
            CrimeFactRow(year=y, category=c, incidents=count, is_year_to_date=y >= current_year)
            for (y, c), count in sorted(totals.items(), key=lambda kv: (-kv[0][0], kv[0][1]))
        ],
        caveat=CRIME_CAVEAT,
        cpd_data_url=registry.get("chi_crimes").page_url,
        citations=live_citations(CRIME_KEYS, as_of=stamp),
        data_health=live_health(CRIME_KEYS),
        degraded=False,
        source_mode="live",
    )


def community_area_names_live(*, timeout_seconds: float | None = None) -> list[tuple[int, str]]:
    """``(number, NAME)`` of every Community Area from the City boundary dataset.

    Names only (no geometry is requested), behind the TTL cache (``DATA_LIVE_CACHE_SECONDS``).
    Raises ``ToolError`` (timeout / upstream_error) when the portal cannot answer.
    """
    rows = cached_query(
        "chi_community_areas",
        (("limit", 100), ("select", "area_numbe, community")),
        timeout_seconds=float(timeout_seconds or DEFAULT_TIMEOUT_SECONDS),
    )
    out: dict[int, str] = {}
    for r in rows:
        n, name = to_int(r.get("area_numbe")), r.get("community")
        if n is not None and n in ALL_AREAS and name:
            out[n] = str(name).strip().upper()
    return sorted(out.items())
