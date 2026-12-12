"""Read endpoints (contracts §4), served from the shared ``zeus-data`` library.

Engine choice: ``zeus-data`` is a synchronous library (one implementation shared with
the MCP server), so these routes use a small, dedicated **sync, read-only** SQLAlchemy
engine and are declared as plain ``def`` handlers. FastAPI runs those in its threadpool,
so the event loop never blocks, and we avoid maintaining an async twin of every query.
The API's async engine (used for conversations, etc.) is left untouched.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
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
    resolve_location,
)
from zeus_data._common import citation
from zeus_data.modes import current_mode

log = logging.getLogger("api.data")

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


def get_data_connection() -> Iterator[Connection | None]:
    """One read-only transaction per request (override in tests).

    An unreachable warehouse yields ``None``: with DATA_MODE=live/auto the mode-dispatched
    functions then read Socrata live (ADR-0008); DB-only routes (and every route with
    DATA_MODE=warehouse) return the contract error envelope (503 ``database_error``).
    """
    try:
        conn = _engine().connect()
    except Exception as exc:  # noqa: BLE001
        log.warning("warehouse unreachable (mode=%s): %s", current_mode().value, type(exc).__name__)
        yield None
        return
    with conn:
        try:
            yield conn
        finally:
            conn.rollback()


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
    if "error" in profile and conn is not None:
        conn.rollback()  # a failed part must not poison the next one (InFailedSqlTransaction)
    live = _as_dict(get_live_conditions(conn, community_area_number, zip, timeout_seconds=t))
    return {
        "next_step": bolt_of_clarity(mode, live),
        "area_profile": profile,
        "live_conditions": live,
    }


def _warehouse_rows(conn: Connection | None, sql: str, probe: str) -> list | None:
    """Rows of ``sql`` when table ``probe`` exists; ``None`` when absent or unreachable.

    Runs inside a SAVEPOINT so a failure never poisons the request's transaction.
    """
    if conn is None:
        return None
    try:
        with conn.begin_nested():
            if not conn.execute(text("select to_regclass(:t)"), {"t": probe}).scalar():
                return None
            return list(conn.execute(text(sql)).mappings().all())
    except Exception as exc:  # noqa: BLE001 — fall back, never 500
        log.warning("warehouse read of %s failed: %s", probe, type(exc).__name__)
        return None


def community_area_names(
    conn: Connection | None, timeout: float
) -> tuple[list[tuple[int, str]], str]:
    """Community Area ``(number, NAME)`` pairs and where they came from.

    ``clean.community_areas`` when the warehouse has it; otherwise a live Socrata query of the
    City's Community Areas boundary dataset (names only, TTL-cached). ``([], "unavailable")``
    when neither answers.
    """
    rows = _warehouse_rows(
        conn,
        "select community_area_number, community_area_name from clean.community_areas",
        "clean.community_areas",
    )
    if rows:
        return (
            sorted(
                (int(r["community_area_number"]), str(r["community_area_name"]).upper())
                for r in rows
                if r["community_area_number"] is not None and r["community_area_name"]
            ),
            "warehouse",
        )
    from zeus_data._common import ToolError
    from zeus_data.realtime.area import community_area_names_live

    try:
        return community_area_names_live(timeout_seconds=timeout), "live"
    except ToolError as exc:
        log.warning("live community area names unavailable: %s", exc.code)
    except Exception as exc:  # noqa: BLE001
        log.warning("live community area names failed: %s", type(exc).__name__)
    return [], "unavailable"


@router.get("/insurance/averages")
def insurance_averages(conn: DataConn):
    """Insurance averages by neighborhood (product decision 2026-12-12).

    Every row carries the **official NAIC Illinois average** (no official source publishes
    neighborhood figures); Chicago-wide **marketplace estimates** are returned separately,
    labelled as estimates with their source. Nothing is invented or blended.

    Community Area names come from ``clean.community_areas``, or live from the City's
    boundary dataset when the warehouse has no such table (DATA_MODE=live, ADR-0008).
    """
    rows = (
        _warehouse_rows(
            conn, "select * from serving.insurance_averages", "serving.insurance_averages"
        )
        or []
    )
    official = {r["line"]: r for r in rows if r["basis"] == "official"}
    estimates = [r for r in rows if r["basis"] == "estimate"]
    ho, rn, cd = official.get("homeowners"), official.get("renters"), official.get("condo")
    year = (ho or rn or {}).get("data_year") if (ho or rn) else None

    areas: list[dict] = []
    names_source = None
    if ho or rn:
        names, names_source = community_area_names(conn, tool_timeout_seconds())
        for number, name in sorted(names, key=lambda a: a[1]):
            areas.append(
                {
                    "community_area_number": number,
                    "community_area_name": name.title(),
                    "homeowners_annual_usd": ho["annual_usd"] if ho else None,
                    "renters_monthly_usd": round(rn["annual_usd"] / 12, 2) if rn else None,
                    "basis": f"Illinois average (NAIC, {year} data)",
                }
            )

    def _src(r):
        return {"url": r["source_url"], "title": r["source_title"], "trust_level": r["trust_level"]}

    cites = [
        {
            "dataset_key": f"insurance:{r['basis']}:{r['source_key']}",
            "dataset_id": "naic" if r["basis"] == "official" else "tavily",
            "title": r["source_title"],
            "url": r["source_url"],
            "record_ids": None,
            "as_of": r["retrieved_at"].isoformat(),
        }
        for r in rows
    ]
    if names_source == "live":
        cites.append(citation("chi_community_areas").model_dump(mode="json"))
    note = (
        "No official source publishes insurance averages by neighborhood, so every row shows "
        f"the official Illinois average (NAIC, {year} data). Chicago-wide figures from "
        "comparison sites are listed separately as estimates. Averages, not quotes: your price "
        "depends on the home, coverage and insurer."
        if (ho or rn)
        else "Insurance averages are being refreshed. Please check back shortly."
    )
    return {
        "averages": areas,
        "official": {
            "homeowners_annual_usd": ho["annual_usd"] if ho else None,
            "renters_annual_usd": rn["annual_usd"] if rn else None,
            "renters_monthly_usd": round(rn["annual_usd"] / 12, 2) if rn else None,
            "condo_annual_usd": cd["annual_usd"] if cd else None,
            "data_year": year,
            "source": _src(ho or rn) if (ho or rn) else None,
        },
        "estimates": [
            {
                "line": r["line"],
                "annual_usd": r["annual_usd"],
                "monthly_usd": round(r["annual_usd"] / 12, 2),
                "source": _src(r),
            }
            for r in estimates
        ],
        "note": note,
        "as_of": max((r["retrieved_at"] for r in rows), default=None),
        "citations": cites,
        "data_health": [],
        "degraded": any(r["basis"] == "estimate" for r in rows) or names_source == "unavailable",
        "community_area_names_source": names_source,
    }
