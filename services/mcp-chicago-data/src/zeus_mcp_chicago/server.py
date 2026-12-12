"""chicago-data MCP server — deterministic, read-only data tools (contracts §3).

Each tool is a thin async wrapper over a ``zeus-data`` function: it borrows a
read-only connection (role ``zeus_mcp`` via ``DATABASE_URL``), runs the sync query
in a worker thread, and returns either the typed result or ``{error:{code,message}}``.
"""

from __future__ import annotations

import hmac
import os
from collections.abc import Callable
from functools import lru_cache
from typing import Annotated, Any, Literal

import anyio
from fastmcp import FastMCP
from pydantic import BaseModel, Field, TypeAdapter
from sqlalchemy.engine import Engine
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from zeus_core import logging as zeus_logging
from zeus_core.settings import (
    DatabaseSettings,
    LimitsSettings,
    RuntimeSettings,
    SecuritySettings,
    SocrataSettings,
    load,
)
from zeus_data import (
    AreaCrimeFactsResult,
    AreaProfileResult,
    BuildingDossierResult,
    DatasetHealthResult,
    ErrorResult,
    QueryDatasetResult,
    ResolveLocationResult,
    create_readonly_engine,
    get_area_crime_facts,
    get_area_profile,
    get_building_dossier,
    get_insurance_providers,
    get_live_conditions,
    list_dataset_health,
    query_dataset,
    read_connection,
    resolve_location,
)
from zeus_data.models import ErrorDetail, InsuranceProvidersResult, LiveConditionsResult
from zeus_data.modes import is_mode_dispatched, needs_connection
from zeus_data.registry import LIVE_QUERY_ALLOWLIST

mcp = FastMCP(
    name="chicago-data",
    instructions=(
        "Deterministic, read-only tools over Chicago and Cook County open data that Zeus has "
        "ingested and checked (AI-Ready). Facts and numbers must come from these tools; never "
        "compute or estimate them yourself. Every result carries `citations` (cite them) and "
        "`data_health`; when `degraded` is true, tell the Resident the data may be out of date "
        "or unverified. Typical flow: resolve_location -> get_building_dossier and/or "
        "get_area_profile. Errors come back as {error:{code,message}}; explain them plainly, "
        "do not retry more than once."
    ),
)

# --------------------------------------------------------------------------- wiring

_engine_override: Engine | None = None


def set_engine(engine: Engine | None) -> None:
    """Inject an engine (tests). ``None`` restores the env-configured engine."""
    global _engine_override
    _engine_override = engine


@lru_cache(maxsize=1)
def _env_engine() -> Engine:
    return create_readonly_engine(load(DatabaseSettings))


def _engine() -> Engine:
    return _engine_override or _env_engine()


@lru_cache(maxsize=1)
def _timeout() -> float:
    return float(load(LimitsSettings).tool_timeout_seconds)


@lru_cache(maxsize=1)
def _socrata() -> SocrataSettings:
    return load(SocrataSettings)


def _dump(result: BaseModel) -> dict[str, Any]:
    return result.model_dump(mode="json")


async def _run_db(fn: Callable[..., BaseModel], *args: Any, **kwargs: Any) -> dict[str, Any]:
    def call() -> BaseModel:
        if not needs_connection(fn):  # DATA_MODE=live: Socrata only (ADR-0008)
            return fn(None, *args, timeout_seconds=_timeout(), **kwargs)
        try:
            engine = _engine()
        except Exception:  # noqa: BLE001 — misconfiguration must still be an error value
            return ErrorResult(
                error=ErrorDetail(code="database_error", message="Data store not configured.")
            )
        try:
            with read_connection(engine) as conn:
                return fn(conn, *args, timeout_seconds=_timeout(), **kwargs)
        except Exception:  # noqa: BLE001 — e.g. connection refused before fn's guard
            if is_mode_dispatched(fn):  # DATA_MODE=auto: no warehouse => live
                return fn(None, *args, timeout_seconds=_timeout(), **kwargs)
            return ErrorResult(
                error=ErrorDetail(
                    code="database_error", message="The data store is unavailable right now."
                )
            )

    return _dump(await anyio.to_thread.run_sync(call))


def _schema(model: type[BaseModel]) -> dict[str, Any]:
    """Output schema = success model OR {error:{code,message}}, unwrapped (contracts §3)."""
    schema = TypeAdapter(model | ErrorResult).json_schema()
    schema["type"] = "object"
    return schema


_ALLOWED = ", ".join(sorted(LIVE_QUERY_ALLOWLIST))

# --------------------------------------------------------------------------- tools


@mcp.tool(
    name="resolve_location",
    output_schema=_schema(ResolveLocationResult),
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False},
)
async def resolve_location_tool(
    query: Annotated[
        str,
        Field(
            description="The address as the Resident wrote it, e.g. '1234 N Example Ave' or "
            "'1234 north example avenue, chicago 60622', or coordinates 'lat, lon'.",
            max_length=200,
        ),
    ],
) -> dict[str, Any]:
    """Resolve a Chicago address (or "lat, lon") to Building, Parcel, Ward and Community Area.

    USE FIRST whenever the Resident mentions a specific address or place; the returned
    `building_id`, `pin14` and `community_area.number` are the inputs for
    get_building_dossier and get_area_profile.

    How to act on `status`:
    - `resolved`: use candidates[0].
    - `ambiguous`: show the Resident the candidates and ask which one they mean. Do NOT pick
      one yourself.
    - `not_found`: ask them to check the house number / street. Do not guess a nearby address.
    - `outside_chicago`: say Zeus only covers the City of Chicago (suburbs like Evanston or Oak
      Park are separate municipalities).

    Do NOT use to look up people, businesses or owners by name; it only matches addresses.
    """
    return await _run_db(resolve_location, query)


@mcp.tool(
    name="get_building_dossier",
    output_schema=_schema(BuildingDossierResult),
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False},
)
async def get_building_dossier_tool(
    building_id: Annotated[
        str,
        Field(description="10-digit building id (pin10) from resolve_location. Never invent one."),
    ],
    pin14: Annotated[
        str | None,
        Field(
            description="Optional 14-digit parcel PIN from resolve_location, to add the Assessor "
            "parcel summary (e.g. a specific condo unit)."
        ),
    ] = None,
) -> dict[str, Any]:
    """Property Dossier for one Building: violations, permits, scofflaw/vacancy flags, 311 by type.

    Use after resolve_location when the Resident asks about a specific building: its condition,
    code violations, permits, landlord history, or before renting/buying.

    Rules for presenting it:
    - `taxpayer_of_record` is who receives the tax bill. Always call it "taxpayer of record",
      NEVER "owner"; the deeded owner can differ (land trusts, LLCs).
    - `sr311_12m_by_type` omits types with fewer than 3 requests (to protect reporters); never
      speculate about what was omitted or who reported anything.
    - Quote counts and dates exactly as returned; cite the `citations` (violations/permits carry
      source record ids).

    Do NOT use for area-level questions (use get_area_profile), for buildings outside Chicago, or
    to profile private individuals.
    """
    return await _run_db(get_building_dossier, building_id, pin14)


@mcp.tool(
    name="get_area_profile",
    output_schema=_schema(AreaProfileResult),
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False},
)
async def get_area_profile_tool(
    community_area_number: Annotated[
        int, Field(ge=1, le=77, description="Chicago Community Area number (1-77).")
    ],
) -> dict[str, Any]:
    """Area Profile for one Community Area: housing conditions, construction, 311, affordability.

    Use when the Resident asks what a neighborhood is like for housing, or wants context around
    an address (take `community_area.number` from resolve_location).

    Fair-housing rules (D3): the profile has the same fields for every area. Present facts with
    their `citywide_context` figures only; NEVER rank areas, call an area good/bad/safe/dangerous,
    or answer "is this a good area for people like me". Always pass on `reporting_caveat`
    (311 volume reflects reporting habits). It contains no crime or demographic data; do not
    add any.

    Do NOT use for a specific building (use get_building_dossier) or for crime questions.
    """
    return await _run_db(get_area_profile, community_area_number)


@mcp.tool(
    name="get_live_conditions",
    output_schema=_schema(LiveConditionsResult),
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False},
)
async def get_live_conditions_tool(
    community_area_number: Annotated[
        int | None, Field(ge=1, le=77, description="Community Area number from resolve_location.")
    ] = None,
    zip: Annotated[  # noqa: A002 — name matches the contract
        str | None, Field(description="5-digit Chicago ZIP (606xx), if known.")
    ] = None,
    topics: Annotated[
        list[str] | None,
        Field(
            description="Subset of: radon, air_quality, weather_alerts, flooding, "
            "extreme_temperature, utility_outages, insurance_costs. Omit for all."
        ),
    ] = None,
) -> dict[str, Any]:
    """Live conditions for a place: radon, air quality, weather alerts, flooding, temperature,
    utility outages and typical insurance costs, refreshed on a schedule from official web
    sources via Tavily (most specific scope first, then citywide).

    Use for a home or neighborhood report, or when the Resident asks about radon, air quality,
    weather, flooding, outages or typical insurance costs.

    Rules: this is LIVE WEB data, always `degraded: true` — say when it was retrieved
    (`retrieved_at`) and cite its `sources`. Report `level` exactly; if it is `unknown`, do not
    invent a risk rating. For weather alerts and extreme temperature, always point to the official
    alert source and never replace it. insurance_costs are averages, not quotes; never recommend
    an insurer. Do NOT use for a specific building's records (use get_building_dossier).
    """
    return await _run_db(get_live_conditions, community_area_number, zip, topics)


@mcp.tool(
    name="get_insurance_providers",
    output_schema=_schema(InsuranceProvidersResult),
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False},
)
async def get_insurance_providers_tool(
    line: Annotated[
        Literal["homeowners", "renters"],
        Field(description="Line of business: homeowners (default) or renters."),
    ] = "homeowners",
) -> dict[str, Any]:
    """Directory of the largest insurer groups in Illinois for a line of business, ordered by
    official NAIC market share (top 10), with sourced product facts and each insurer's own site.

    Use when the Resident asks which companies sell homeowners/condo/renters insurance in
    Illinois or where to start shopping for a quote.

    Neutrality rules (Zeus takes no compensation from anyone it lists):
    - Present it as a directory ordered by market share and always show `ordering_rule`.
      Market share means size, not quality. Never recommend an insurer, never call one "best",
      "top-rated" or "cheapest", and never re-rank the list.
    - Prices need a personal quote: never estimate a premium. Mention `average_premium_usd` only
      if it is not null, with its source.
    - Mention `complaint_index` only if it is not null, and only together with its
      `complaint_index_year` and source (NAIC complaint index: 1.00 = the national average for
      an insurer of that size; above 1.00 = more complaints than average).
    - A product fact that is null means "not stated on the insurer's site", not "not offered".
    - Link `official_site_url` only; no other links to quote sites. Cite `sources`; this is
      live web data (`degraded: true`), say when it was retrieved.
    Do NOT use for a specific building's records or for insurance cost averages (use
    get_live_conditions topic insurance_costs).
    """
    return await _run_db(get_insurance_providers, line)


@mcp.tool(
    name="get_area_crime_facts",
    output_schema=_schema(AreaCrimeFactsResult),
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False},
)
async def get_area_crime_facts_tool(
    community_area_number: Annotated[
        int, Field(ge=1, le=77, description="Chicago Community Area number (1-77).")
    ],
) -> dict[str, Any]:
    """Call ONLY when the resident explicitly asks about crime or safety. Never compare areas.

    Returns yearly counts of police-reported incidents (violent / property / other) for ONE
    Community Area: the last 5 full years plus year-to-date (`is_year_to_date`).

    Never call this proactively, as part of a general area or building overview, or for several
    areas to compare them. Never label an area safe/unsafe or rank it. Always show the `caveat`
    text verbatim and link `cpd_data_url`. There is no block- or building-level crime data.
    """
    return await _run_db(get_area_crime_facts, community_area_number)


@mcp.tool(
    name="query_dataset",
    output_schema=_schema(QueryDatasetResult),
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": True},
)
async def query_dataset_tool(
    dataset_key: Annotated[str, Field(description=f"One of: {_ALLOWED}.")],
    where: Annotated[
        str | None,
        Field(description="Optional SoQL $where, e.g. \"sr_type = 'No Heat'\".", max_length=1000),
    ] = None,
    select: Annotated[
        str | None, Field(description="Optional SoQL $select column list.", max_length=1000)
    ] = None,
    limit: Annotated[int, Field(description="Rows to return; clamped to 1-50.")] = 50,
) -> dict[str, Any]:
    """LAST RESORT: query an allowlisted open-data dataset live on its Socrata portal.

    Use only when no other chicago-data tool covers the question (e.g. a specific permit
    detail not in the dossier). Results are live, unverified and NOT matched to buildings:
    the result is always `degraded: true, live: true`, and your answer must say the data is
    live/unverified. Max 50 rows.

    Do NOT use when resolve_location / get_building_dossier / get_area_profile can answer;
    never use it to search for people by name; crime incidents and Assessor taxpayer names
    are not available live.
    """
    return await anyio.to_thread.run_sync(
        lambda: _dump(
            query_dataset(
                None,
                dataset_key,
                where,
                select,
                limit,
                socrata=_socrata(),
                timeout_seconds=_timeout(),
            )
        )
    )


@mcp.tool(
    name="list_dataset_health",
    output_schema=_schema(DatasetHealthResult),
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False},
)
async def list_dataset_health_tool() -> dict[str, Any]:
    """Freshness status of every ingested dataset (fresh / stale / degraded, last ingested time).

    Use when the Resident asks how current the data is, or to explain a `degraded` result.
    Do NOT call routinely: every other tool already reports the health of the data it used.
    """
    return await _run_db(list_dataset_health)


# --------------------------------------------------------------------------- ops


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


class BearerTokenMiddleware(BaseHTTPMiddleware):
    """Only internal callers holding INTERNAL_SERVICE_TOKEN may use the MCP endpoint."""

    def __init__(self, app, token: str) -> None:  # noqa: ANN001
        super().__init__(app)
        self._expected = f"Bearer {token}".encode()

    async def dispatch(self, request: Request, call_next):  # noqa: ANN001
        if request.url.path == "/healthz":
            return await call_next(request)
        supplied = request.headers.get("authorization", "").encode()
        if not hmac.compare_digest(supplied, self._expected):
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        return await call_next(request)


def create_app():  # noqa: ANN201
    runtime = load(RuntimeSettings)
    zeus_logging.configure("mcp-chicago-data", runtime.log_level)
    security = load(SecuritySettings)
    load(DatabaseSettings)  # fail fast at startup if DATABASE_URL is missing
    app = mcp.http_app(path="/mcp")
    app.add_middleware(
        BearerTokenMiddleware, token=security.internal_service_token.get_secret_value()
    )
    return app


def run() -> None:
    import uvicorn

    uvicorn.run(create_app(), host="0.0.0.0", port=int(os.environ.get("PORT", "8100")))  # noqa: S104
