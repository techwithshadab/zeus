"""Property Dossier: one Building (pin10), optionally one of its Parcels (pin14)."""

from __future__ import annotations

import re
from typing import Any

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
    BuildingDossier,
    BuildingDossierResult,
    ParcelSummary,
    Sr311ByType,
    TaxpayerOfRecord,
)
from zeus_data.modes import data_mode

#: Anti-retaliation floor (contracts §2). The pipeline omits smaller counts; we re-check.
SR311_MIN_COUNT = 3

_PIN10 = re.compile(r"^\d{10}$")
_PIN14 = re.compile(r"^\d{14}$")


def _digits(value: str) -> str:
    return re.sub(r"[\s-]", "", value or "")


def _sr311(counts: Any) -> Sr311ByType:
    raw = parse_json(counts, {}) or {}
    safe = {
        str(k): int(v)
        for k, v in raw.items()
        if isinstance(v, int | float) and int(v) >= SR311_MIN_COUNT
    }
    return Sr311ByType(counts=dict(sorted(safe.items(), key=lambda kv: (-kv[1], kv[0]))))


@data_mode("get_building_dossier")
@guarded
def get_building_dossier(
    conn: Connection,
    building_id: str,
    pin14: str | None = None,
    *,
    timeout_seconds: float | None = None,
) -> BuildingDossierResult:
    """The pre-computed dossier for a Building, plus its Parcel summary when ``pin14`` is given."""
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

    apply_statement_timeout(conn, timeout_seconds)
    row = (
        conn.execute(
            text("select * from serving.building_dossier where building_id = :b"), {"b": bid}
        )
        .mappings()
        .first()
    )
    if row is None:
        raise ToolError("not_found", f"No building found with building_id {bid}.")

    parcel_row = None
    message = None
    if pin is not None:
        parcel_row = (
            conn.execute(text("select * from serving.parcel_summary where pin14 = :p"), {"p": pin})
            .mappings()
            .first()
        )
        if parcel_row is None:
            message = f"No Assessor parcel record found for PIN {pin}."

    freshness = parse_json(row["source_freshness"], {}) or {}
    open_violations = parse_json(row["open_violations"], []) or []
    recent_permits = parse_json(row["recent_permits"], []) or []

    building = BuildingDossier(
        building_id=row["building_id"],
        pin10=row["pin10"],
        primary_address=row["primary_address"],
        addresses=list(row["addresses"] or []),
        lat=row["lat"],
        lon=row["lon"],
        ward=row["ward"],
        community_area_number=row["community_area_number"],
        community_area_name=row["community_area_name"],
        year_built=row["year_built"],
        building_class=row["building_class"],
        num_units=row["num_units"],
        parcel_count=row["parcel_count"],
        violations_total=row["violations_total"],
        violations_open=row["violations_open"],
        violations_last_5y=row["violations_last_5y"],
        last_violation_date=row["last_violation_date"],
        open_violations=open_violations[:25],
        permits_last_10y=row["permits_last_10y"],
        last_permit_date=row["last_permit_date"],
        recent_permits=recent_permits[:15],
        is_scofflaw=row["is_scofflaw"],
        scofflaw_list_date=row["scofflaw_list_date"],
        vacant_violations=row["vacant_violations"],
        house_share_prohibited=row["house_share_prohibited"],
        sr311_12m_by_type=_sr311(row["sr311_12m_by_type"]),
        taxpayer_of_record=TaxpayerOfRecord.from_assessor_name(row["taxpayer_of_record"]),
        source_freshness=freshness,
        data_as_of=row["data_as_of"],
    )
    parcel = None
    if parcel_row is not None:
        parcel = ParcelSummary(
            pin14=parcel_row["pin14"],
            building_id=parcel_row["building_id"],
            property_class=parcel_row["property_class"],
            township_name=parcel_row["township_name"],
            year_built=parcel_row["year_built"],
            bldg_sf=parcel_row["bldg_sf"],
            land_sf=parcel_row["land_sf"],
            beds=parcel_row["beds"],
            apts=parcel_row["apts"],
            taxpayer_of_record=TaxpayerOfRecord.from_assessor_name(
                parcel_row["taxpayer_of_record"]
            ),
            assessor_year=parcel_row["assessor_year"],
            data_as_of=parcel_row["data_as_of"],
        )

    required = registry.REQUIRED["get_building_dossier"]
    health = load_health(conn, required)
    record_ids: dict[str, list[str | None] | None] = {
        "chi_building_violations": [v.source_record_id for v in building.open_violations],
        "chi_building_permits": [p.source_record_id for p in building.recent_permits],
    }
    citations = [
        citation(k, record_ids=record_ids.get(k), as_of=as_of_for(k, health, freshness))
        for k in required
    ]
    return BuildingDossierResult(
        building=building,
        parcel=parcel,
        message=message,
        citations=citations,
        data_health=health,
        degraded=is_degraded(health),
    )
