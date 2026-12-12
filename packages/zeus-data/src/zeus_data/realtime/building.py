"""Live ``get_building_dossier``: Assessor (by PIN) + City records matched by normalized address.

Step 1 (concurrent, by PIN): parcel addresses, parcel universe, address points,
residential characteristics, house-share list. Step 2 (concurrent, by the building's
addresses): violations, permits, 311 by type, scofflaw, vacant-building violations, and the
Ward / Community Area spatial lookups.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from zeus_data import registry
from zeus_data._common import ToolError, guarded
from zeus_data.building import _PIN10, _PIN14, _digits, _sr311
from zeus_data.models import (
    BuildingDossier,
    BuildingDossierResult,
    OpenViolation,
    ParcelSummary,
    RecentPermit,
    TaxpayerOfRecord,
)
from zeus_data.realtime.client import Deadline, lit, now, parallel, query, ttl_cached
from zeus_data.realtime.common import (
    AddressKey,
    address_key,
    community_area_at,
    live_citations,
    live_health,
    soql_match_components,
    soql_match_string,
    to_date,
    to_float,
    to_int,
    ward_at,
)

KEYS = registry.REQUIRED["get_building_dossier"]
MAX_ADDRESSES = 12
_APTS = {"NONE": 0, "ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5, "SIX": 6}


def years_before(day: date, years: int) -> date:
    """Same calendar day ``years`` earlier; 29 Feb maps to 28 Feb (``date.replace`` raises)."""
    try:
        return day.replace(year=day.year - years)
    except ValueError:
        return day.replace(year=day.year - years, day=28)


def _latest(rows: list[dict[str, Any]], field: str = "year") -> list[dict[str, Any]]:
    def year(r: dict[str, Any]) -> float:
        try:
            return float(r.get(field) or 0)
        except ValueError:
            return 0.0

    top = max((year(r) for r in rows), default=0.0)
    return [r for r in rows if year(r) == top]


def _q(key: str, params: dict[str, Any], deadline: Deadline) -> list[dict[str, Any]]:
    return query(registry.get(key), params, deadline)


def _count(rows: list[dict[str, Any]]) -> int:
    return (to_int(rows[0].get("n")) or 0) if rows else 0


def _apts(value: Any) -> int | None:
    if value is None:
        return None
    if str(value).isdigit():
        return int(value)
    return _APTS.get(str(value).strip().upper())


@ttl_cached
@guarded
def get_building_dossier_live(
    building_id: str, pin14: str | None = None, *, timeout_seconds: float | None = None
) -> BuildingDossierResult:
    """Live twin of :func:`zeus_data.building.get_building_dossier` (same output model)."""
    bid = _digits(building_id)
    if not _PIN10.match(bid):
        raise ToolError(
            "invalid_input", "building_id must be the 10-digit building PIN (first 10 digits)."
        )
    pin = _digits(pin14) if pin14 else None
    if pin is not None:
        if not _PIN14.match(pin):
            raise ToolError("invalid_input", "pin14 must be a 14-digit Cook County PIN.")
        if not pin.startswith(bid):
            raise ToolError("invalid_input", "pin14 does not belong to this building_id.")
    deadline = Deadline(timeout_seconds)
    failed: set[str] = set()
    by_pin10 = f"pin10={lit(bid)}"
    pin_prefix = f"starts_with(pin, {lit(bid)})"

    step1 = parallel(
        {
            "cc_parcel_addresses": lambda: _q(
                "cc_parcel_addresses",
                {
                    "select": "pin, year, prop_address_full, prop_address_zipcode_1, "
                    "mail_address_name",
                    "where": by_pin10,
                    "order": "year DESC",
                    "limit": 400,
                },
                deadline,
            ),
            "cc_parcel_universe": lambda: _q(
                "cc_parcel_universe",
                {
                    "select": "pin, year, class, township_name, lat, lon",
                    "where": by_pin10,
                    "order": "year DESC",
                    "limit": 400,
                },
                deadline,
            ),
            "cc_address_points": lambda: _q(
                "cc_address_points",
                {"select": "cmpaddabrv, pin, lat, long", "where": pin_prefix, "limit": 200},
                deadline,
            ),
            "cc_res_characteristics": lambda: _q(
                "cc_res_characteristics",
                {
                    "select": "pin, year, char_yrblt, char_bldg_sf, char_land_sf, char_beds, "
                    "char_apts",
                    "where": pin_prefix,
                    "order": "year DESC",
                    "limit": 200,
                },
                deadline,
            ),
            "chi_house_share_prohibited": lambda: _q(
                "chi_house_share_prohibited",
                {"select": "count(*) as n", "where": f"pin={lit(bid)}"},
                deadline,
            ),
        },
        deadline,
    )

    def rows_of(key: str) -> list[dict[str, Any]]:
        v = step1[key]
        if isinstance(v, BaseException):
            failed.add(key)
            return []
        return v

    addresses_rows = _latest(rows_of("cc_parcel_addresses"))
    universe = _latest(rows_of("cc_parcel_universe"))
    points = rows_of("cc_address_points")
    chars = _latest(rows_of("cc_res_characteristics"))
    house_share = step1["chi_house_share_prohibited"]

    if {"cc_parcel_addresses", "cc_parcel_universe", "cc_address_points"} <= failed:
        err = step1["cc_parcel_universe"]
        raise (
            err
            if isinstance(err, ToolError)
            else ToolError("upstream_error", "The open-data portal could not be reached.")
        )
    if not addresses_rows and not universe and not points:
        raise ToolError("not_found", f"No building found with building_id {bid}.")

    # --- addresses of the building (Assessor first, then address points)
    addresses: list[str] = []
    for r in sorted(addresses_rows, key=lambda r: r.get("pin") or ""):
        a = str(r.get("prop_address_full") or "").strip().upper()
        if a and a not in addresses:
            addresses.append(a)
    for p in points:
        a = str(p.get("cmpaddabrv") or "").strip().upper()
        if a and a not in addresses:
            addresses.append(a)
    keys: list[AddressKey] = []
    for a in addresses:
        k = address_key(a)
        if k is not None and k not in keys:
            keys.append(k)
    keys = keys[:MAX_ADDRESSES]

    lat = lon = None
    for r in [*points, *universe]:
        lat = to_float(r.get("lat"))
        lon = to_float(r.get("long") if "long" in r else r.get("lon"))
        if lat is not None and lon is not None:
            break

    # --- step 2: City records by address + geography
    today = now().date()
    sr_end = today - timedelta(days=30)
    sr_start = sr_end - timedelta(days=365)
    five_y = years_before(today, 5)
    ten_y = years_before(today, 10)
    tasks: dict[str, Any] = {}
    if keys:
        v_where = soql_match_components(keys)
        p_where = soql_match_components(keys, name_has_type=True)
        tasks.update(
            {
                "v_status": lambda: _q(
                    "chi_building_violations",
                    {
                        "select": "violation_status, count(*) as n, max(violation_date) as last",
                        "where": v_where,
                        "group": "violation_status",
                    },
                    deadline,
                ),
                "v_5y": lambda: _q(
                    "chi_building_violations",
                    {
                        "select": "count(*) as n",
                        "where": f"({v_where}) AND violation_date >= {lit(five_y.isoformat())}",
                    },
                    deadline,
                ),
                "v_open": lambda: _q(
                    "chi_building_violations",
                    {
                        "select": "id, violation_code, violation_description, violation_status, "
                        "violation_date",
                        "where": f"({v_where}) AND violation_status='OPEN'",
                        "order": "violation_date DESC, id DESC",
                        "limit": 25,
                    },
                    deadline,
                ),
                "p_10y": lambda: _q(
                    "chi_building_permits",
                    {
                        "select": "count(*) as n",
                        "where": f"({p_where}) AND issue_date >= {lit(ten_y.isoformat())}",
                    },
                    deadline,
                ),
                "p_recent": lambda: _q(
                    "chi_building_permits",
                    {
                        "select": "id, permit_, permit_type, work_description, issue_date",
                        "where": f"({p_where}) AND issue_date IS NOT NULL",
                        "order": "issue_date DESC, id DESC",
                        "limit": 15,
                    },
                    deadline,
                ),
                "sr311": lambda: _q(
                    "chi_311",
                    {
                        "select": "sr_type, count(*) as n",
                        "where": f"({v_where}) AND created_date >= {lit(sr_start.isoformat())} "
                        f"AND created_date < {lit(sr_end.isoformat())}",
                        "group": "sr_type",
                    },
                    deadline,
                ),
                "scofflaw": lambda: _q(
                    "chi_scofflaw",
                    {
                        "select": "max(building_list_date) as last, count(*) as n",
                        "where": soql_match_string("address", keys),
                    },
                    deadline,
                ),
                "vacant": lambda: _q(
                    "chi_vacant_violations",
                    {
                        "select": "count(*) as n",
                        "where": soql_match_string("property_address", keys),
                    },
                    deadline,
                ),
            }
        )
    if lat is not None and lon is not None:
        tasks["ward"] = lambda: ward_at(lat, lon, deadline)
        tasks["ca"] = lambda: community_area_at(lat, lon, deadline)
    step2 = parallel(tasks, deadline) if tasks else {}

    dataset_of = {
        "v_status": "chi_building_violations",
        "v_5y": "chi_building_violations",
        "v_open": "chi_building_violations",
        "p_10y": "chi_building_permits",
        "p_recent": "chi_building_permits",
        "sr311": "chi_311",
        "scofflaw": "chi_scofflaw",
        "vacant": "chi_vacant_violations",
        "ward": "chi_wards_2023",
        "ca": "chi_community_areas",
    }

    def got(name: str) -> Any:
        v = step2.get(name)
        if isinstance(v, BaseException):
            failed.add(dataset_of[name])
            return None
        return v

    v_status = got("v_status")
    v_open = got("v_open") or []
    p_recent = got("p_recent") or []
    sr = got("sr311")
    scoff = got("scofflaw")
    vacant = got("vacant")
    ward = got("ward")
    ca = got("ca") or (None, None)
    v_5y = got("v_5y")
    p_10y = got("p_10y")

    violations_total = violations_open = None
    last_violation = None
    if v_status is not None:
        violations_total = sum(to_int(r.get("n")) or 0 for r in v_status)
        violations_open = sum(
            to_int(r.get("n")) or 0
            for r in v_status
            if str(r.get("violation_status") or "").upper() == "OPEN"
        )
        dates = [d for d in (to_date(r.get("last")) for r in v_status) if d]
        last_violation = max(dates) if dates else None

    open_violations = [
        OpenViolation(
            violation_code=r.get("violation_code"),
            description=r.get("violation_description"),
            status=r.get("violation_status"),
            violation_date=to_date(r.get("violation_date")),
            source_record_id=r.get("id"),
        )
        for r in v_open
    ]
    recent_permits = [
        RecentPermit(
            permit_number=r.get("permit_"),
            permit_type=r.get("permit_type"),
            work_description=r.get("work_description"),
            issue_date=to_date(r.get("issue_date")),
            source_record_id=r.get("id"),
        )
        for r in p_recent
    ]
    sr_counts = {
        str(r.get("sr_type")): to_int(r.get("n")) or 0 for r in (sr or []) if r.get("sr_type")
    }

    taxpayer = None
    for r in sorted(addresses_rows, key=lambda r: r.get("pin") or ""):
        if r.get("mail_address_name"):
            taxpayer = str(r["mail_address_name"]).strip()
            break
    pins = {r.get("pin") for r in [*addresses_rows, *universe] if r.get("pin")}
    building_class = next((r.get("class") for r in universe if r.get("class")), None)
    year_built = next((to_int(r.get("char_yrblt")) for r in chars if r.get("char_yrblt")), None)
    units = [u for u in (_apts(r.get("char_apts")) for r in chars) if u is not None]
    stamp = now()
    freshness = {k: stamp.isoformat() for k in KEYS if k not in failed}

    building = BuildingDossier(
        building_id=bid,
        pin10=bid,
        primary_address=addresses[0] if addresses else None,
        addresses=addresses,
        lat=lat,
        lon=lon,
        ward=ward,
        community_area_number=ca[0],
        community_area_name=ca[1],
        year_built=year_built,
        building_class=building_class,
        num_units=(sum(units) or None) if units else None,
        parcel_count=len(pins) or None,
        violations_total=violations_total,
        violations_open=violations_open,
        violations_last_5y=None if v_5y is None else (to_int(v_5y[0].get("n")) if v_5y else 0),
        last_violation_date=last_violation,
        open_violations=open_violations,
        permits_last_10y=None if p_10y is None else (to_int(p_10y[0].get("n")) if p_10y else 0),
        last_permit_date=recent_permits[0].issue_date if recent_permits else None,
        recent_permits=recent_permits,
        is_scofflaw=None if scoff is None else _count(scoff) > 0,
        scofflaw_list_date=to_date(scoff[0].get("last")) if scoff else None,
        vacant_violations=None if vacant is None else _count(vacant),
        house_share_prohibited=(
            None if isinstance(house_share, BaseException) else _count(house_share) > 0
        ),
        sr311_12m_by_type=_sr311(sr_counts),
        taxpayer_of_record=TaxpayerOfRecord.from_assessor_name(taxpayer),
        source_freshness=freshness,
        data_as_of=stamp,
    )

    parcel = None
    message = None
    if pin is not None:
        u = next((r for r in universe if r.get("pin") == pin), None)
        c = next((r for r in chars if r.get("pin") == pin), None)
        a = next((r for r in addresses_rows if r.get("pin") == pin), None)
        if u is None and c is None and a is None:
            message = f"No Assessor parcel record found for PIN {pin}."
        else:
            parcel = ParcelSummary(
                pin14=pin,
                building_id=bid,
                property_class=(u or {}).get("class"),
                township_name=(u or {}).get("township_name"),
                year_built=to_int((c or {}).get("char_yrblt")),
                bldg_sf=to_int((c or {}).get("char_bldg_sf")),
                land_sf=to_int((c or {}).get("char_land_sf")),
                beds=to_int((c or {}).get("char_beds")),
                apts=_apts((c or {}).get("char_apts")),
                taxpayer_of_record=TaxpayerOfRecord.from_assessor_name(
                    (a or {}).get("mail_address_name")
                ),
                assessor_year=to_int((u or c or a or {}).get("year")),
                data_as_of=stamp,
            )

    record_ids = {
        "chi_building_violations": [v.source_record_id for v in open_violations],
        "chi_building_permits": [p.source_record_id for p in recent_permits],
    }
    return BuildingDossierResult(
        building=building,
        parcel=parcel,
        message=message,
        citations=live_citations(KEYS, record_ids, stamp),
        data_health=live_health(KEYS, failed),
        degraded=bool(failed),
        source_mode="live",
    )
