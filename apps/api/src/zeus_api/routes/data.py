"""Read endpoints (contracts §4), served from the shared ``zeus-data`` library.

Engine choice: ``zeus-data`` is a synchronous library (one implementation shared with
the MCP server), so these routes use a small, dedicated **sync, read-only** SQLAlchemy
engine and are declared as plain ``def`` handlers. FastAPI runs those in its threadpool,
so the event loop never blocks, and we avoid maintaining an async twin of every query.
The API's async engine (used for conversations, etc.) is left untouched.
"""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.engine import Connection, Engine
from zeus_core.settings import DatabaseSettings, LimitsSettings, load
from zeus_data import (
    AreaProfileResult,
    BuildingDossierResult,
    DatasetHealthResult,
    ErrorResult,
    InsuranceProvidersResult,
    LiveConditionsResult,
    ResolveLocationResult,
    create_readonly_engine,
    get_area_profile,
    get_building_dossier,
    get_insurance_providers,
    get_live_conditions,
    list_dataset_health,
    read_connection,
    resolve_location,
)

router = APIRouter(prefix="/v1", tags=["data"])

_STATUS_BY_CODE = {
    "invalid_input": 400,
    "invalid_query": 400,
    "dataset_not_allowed": 400,
    "not_found": 404,
    "upstream_error": 502,
    "database_error": 503,
    "timeout": 504,
    "internal_error": 500,
}
_ERRORS = {code: {"model": ErrorResult} for code in sorted(set(_STATUS_BY_CODE.values()))}


@lru_cache(maxsize=1)
def _engine() -> Engine:
    return create_readonly_engine(load(DatabaseSettings), pool_size=5, max_overflow=5)


@lru_cache(maxsize=1)
def tool_timeout_seconds() -> float:
    return float(load(LimitsSettings).tool_timeout_seconds)


def get_data_connection() -> Iterator[Connection]:
    """One read-only transaction per request (override in tests)."""
    with read_connection(_engine()) as conn:
        yield conn


DataConn = Annotated[Connection, Depends(get_data_connection)]


def _respond(result: BaseModel) -> BaseModel | JSONResponse:
    if isinstance(result, ErrorResult):
        return JSONResponse(
            status_code=_STATUS_BY_CODE.get(result.error.code, 500),
            content=result.model_dump(mode="json"),
        )
    return result


@router.get("/locations/resolve", response_model=ResolveLocationResult, responses=_ERRORS)
def resolve(conn: DataConn, q: Annotated[str, Query(min_length=1, max_length=200)]):
    """Resolve a free-text Chicago address (or "lat, lon") to Location candidates."""
    return _respond(resolve_location(conn, q, timeout_seconds=tool_timeout_seconds()))


@router.get(
    "/buildings/{building_id}/dossier", response_model=BuildingDossierResult, responses=_ERRORS
)
def building_dossier(
    conn: DataConn,
    building_id: Annotated[str, Path(max_length=20)],
    pin14: Annotated[str | None, Query(max_length=20)] = None,
):
    """Property Dossier for a Building (pin10), plus the Parcel summary when `pin14` is given."""
    return _respond(
        get_building_dossier(conn, building_id, pin14, timeout_seconds=tool_timeout_seconds())
    )


@router.get(
    "/areas/{community_area_number}/profile", response_model=AreaProfileResult, responses=_ERRORS
)
def area_profile(conn: DataConn, community_area_number: Annotated[int, Path(ge=1, le=77)]):
    """Area Profile for one Community Area, with citywide context (no ranking)."""
    return _respond(
        get_area_profile(conn, community_area_number, timeout_seconds=tool_timeout_seconds())
    )


@router.get(
    "/areas/{community_area_number}/live-conditions",
    response_model=LiveConditionsResult,
    responses=_ERRORS,
)
def area_live_conditions(
    conn: DataConn,
    community_area_number: Annotated[int, Path(ge=1, le=77)],
    zip: str | None = None,  # noqa: A002
):
    """Live conditions (radon, air quality, alerts…) for a Community Area; live web data."""
    return _respond(
        get_live_conditions(
            conn, community_area_number, zip, timeout_seconds=tool_timeout_seconds()
        )
    )


@router.get("/insurance/providers", response_model=InsuranceProvidersResult, responses=_ERRORS)
def insurance_providers(
    conn: DataConn,
    line: Annotated[str, Query(pattern="^(homeowners|renters)$")] = "homeowners",
):
    """Insurer groups ordered by official Illinois market share (a directory, not a ranking
    of quality; contracts §6). Live web data."""
    return _respond(get_insurance_providers(conn, line, timeout_seconds=tool_timeout_seconds()))


@router.get("/datasets/health", response_model=DatasetHealthResult, responses=_ERRORS)
def datasets_health(conn: DataConn):
    """Freshness of every ingested dataset."""
    return _respond(list_dataset_health(conn, timeout_seconds=tool_timeout_seconds()))


# --------------------------------------------------------------------------- home report (§4a)
def _as_dict(result):
    return result.model_dump(mode="json") if hasattr(result, "model_dump") else result


def bolt_of_clarity(mode: str, live: dict) -> dict:
    """Deterministic 'bolt of clarity' (no model): the single most important next step.

    Priority: an active high-level official alert → radon testing for buyers →
    building record check for renters.
    """
    conditions = (
        {c["topic"]: c for c in (live.get("conditions") or [])} if "error" not in live else {}
    )
    for topic in ("weather_alerts", "extreme_temperature", "flooding"):
        c = conditions.get(topic)
        if c and c.get("level") == "high":
            src = (c.get("sources") or [{}])[0]
            return {
                "title": "Check the active weather alert first",
                "detail": c.get("summary", ""),
                "action": {"label": "Open the official alert", "url": src.get("url")},
            }
    if mode == "buy":
        radon = conditions.get("radon")
        detail = (
            radon["summary"]
            if radon
            else "Radon varies from house to house; the only way to know is to test."
        )
        return {
            "title": "Make a radon test part of your inspection",
            "detail": detail,
            "action": {"label": "Ask Zeus about this home", "url": None},
        }
    return {
        "title": "Look up the building before you sign",
        "detail": "Check its open violations, permit history and 311 patterns, and ask the "
        "landlord about anything open.",
        "action": {"label": "Check an address", "url": None},
    }


@router.get("/areas/{community_area_number}/report")
def area_report(
    conn: DataConn,
    community_area_number: Annotated[int, Path(ge=1, le=77)],
    mode: Annotated[str, Query(pattern="^(rent|buy)$")] = "buy",
    zip: str | None = None,  # noqa: A002
):
    """Neighborhood home report: bolt of clarity + Area Profile + live conditions.

    Each part may independently be `{error}` (e.g. the profile not built yet).
    """
    t = tool_timeout_seconds()
    profile = _as_dict(get_area_profile(conn, community_area_number, timeout_seconds=t))
    if "error" in profile:
        conn.rollback()  # a failed part must not poison the next one (InFailedSqlTransaction)
    live = _as_dict(get_live_conditions(conn, community_area_number, zip, timeout_seconds=t))
    return {
        "next_step": bolt_of_clarity(mode, live),
        "area_profile": profile,
        "live_conditions": live,
    }


@router.get("/insurance/averages")
def insurance_averages(conn: DataConn):
    """Neighborhood insurance averages.

    No official source publishes these per Community Area, so `averages` is empty rather
    than invented; the note carries the citywide context (cited) from live conditions.
    """
    live = _as_dict(
        get_live_conditions(
            conn, None, None, ["insurance_costs"], timeout_seconds=tool_timeout_seconds()
        )
    )
    cond = (live.get("conditions") or [None])[0] if "error" not in live else None
    note = (
        "Neighborhood-level insurance averages aren't published by an official source yet, so "
        "Zeus doesn't show per-area figures. "
        + (f"Citywide context: {cond['summary']}" if cond else "")
    ).strip()
    return {
        "averages": [],
        "note": note,
        "as_of": cond["retrieved_at"] if cond else None,
        "citations": live.get("citations", []) if "error" not in live else [],
        "data_health": live.get("data_health", []) if "error" not in live else [],
        "degraded": True,
    }
