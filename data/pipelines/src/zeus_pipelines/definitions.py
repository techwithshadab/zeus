"""Dagster code location for Zeus's data platform.

Assets:

* ``warehouse_connectivity`` — verifies the pipelines role can reach Postgres (PostGIS/pgvector).
* ``live_conditions_fast`` — weather alerts, extreme temperature, air quality, utility outages
  → ``serving.live_conditions`` every 30 minutes (contracts §5, ADR-0007).
* ``live_conditions_slow`` — radon, flooding, insurance costs → daily.
* ``insurance_averages`` — NAIC Illinois averages + marketplace estimates → monthly (§4a.1).
* ``insurance_providers`` — top insurers by Illinois market share → monthly (§6).

Every schedule's ``default_status`` is RUNNING, so the daemon runs them as soon as the code
location loads (no clicking in the UI). Credentials come from the environment only:
``DATABASE_URL`` (role ``zeus_pipelines``) and ``TAVILY_API_KEY``.

The Socrata warehouse pipeline (dlt + dbt → ``serving.*`` building/area tables) is paused on
branch ``wip/warehouse-pipeline``; the app reads those facts live (DATA_MODE, ADR-0008).
"""

# No ``from __future__ import annotations``: Dagster inspects the ``context`` annotation.
import functools
import os
from collections.abc import Mapping

from dagster import (
    AssetExecutionContext,
    AssetSelection,
    Backoff,
    DefaultScheduleStatus,
    Definitions,
    Failure,
    MaterializeResult,
    RetryPolicy,
    ScheduleDefinition,
    asset,
    define_asset_job,
)
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from zeus_core.settings import DatabaseSettings, load

from zeus_pipelines import insurance_averages as ins_avg
from zeus_pipelines import insurance_providers as ins_prov
from zeus_pipelines import live_conditions as lc

FAST_TOPICS = ("weather_alerts", "extreme_temperature", "air_quality", "utility_outages")
SLOW_TOPICS = ("radon", "flooding", "insurance_costs")
#: Topics whose source is Tavily (the others use official keyless APIs).
TAVILY_TOPICS = frozenset({"utility_outages", "insurance_costs"})

FAST_CRON = "*/30 * * * *"
DAILY_CRON = "15 5 * * *"  # 05:15 Chicago
MONTHLY_CRON = "30 4 2 * *"  # 2nd of the month, 04:30 Chicago
TIMEZONE = "America/Chicago"

NETWORK_RETRY = RetryPolicy(max_retries=3, delay=60, backoff=Backoff.EXPONENTIAL)


@functools.lru_cache(maxsize=1)
def pipelines_engine() -> Engine:
    """One pooled engine per process, from ``DATABASE_URL`` (role ``zeus_pipelines``)."""
    db = load(DatabaseSettings)
    return create_engine(db.sqlalchemy_url, pool_pre_ping=True, pool_size=2, max_overflow=2)


def tavily_key() -> str | None:
    key = (os.environ.get("TAVILY_API_KEY") or "").strip()
    return key or None


def _require_tavily() -> str:
    key = tavily_key()
    if key is None:
        # A config problem: retrying will not help.
        raise Failure(
            description="TAVILY_API_KEY is not set for the Dagster services.",
            allow_retries=False,
        )
    return key


def _result(
    status: Mapping[str, str], extra: Mapping[str, object] | None = None
) -> MaterializeResult:
    """Metadata = per-item statuses; fail (so RetryPolicy applies) when nothing succeeded."""
    statuses = {k: str(v) for k, v in status.items()}
    errors = [k for k, v in statuses.items() if v.startswith("error")]
    if statuses and len(errors) == len(statuses):
        raise Failure(
            description=f"Every item failed: {', '.join(errors)}",
            metadata={"statuses": statuses},
        )
    ok = sum(1 for v in statuses.values() if v.startswith("ok"))
    return MaterializeResult(
        metadata={
            "statuses": statuses,
            "ok": ok,
            "errors": len(errors),
            **(extra or {}),
        }
    )


def _count_rows(engine: Engine, sql: str, params: Mapping[str, object] | None = None) -> int:
    try:
        with engine.connect() as conn:
            return int(conn.execute(text(sql), dict(params or {})).scalar() or 0)
    except Exception:  # noqa: BLE001 — metadata only; never fail the asset on a count
        return -1


def _refresh_live_conditions(
    context: AssetExecutionContext,
    topics: tuple[str, ...],
) -> MaterializeResult:
    key = tavily_key()
    run = [t for t in topics if key is not None or t not in TAVILY_TOPICS]
    skipped = {t: "skipped: TAVILY_API_KEY not set" for t in topics if t not in run}
    if skipped:
        context.log.warning(f"TAVILY_API_KEY not set; skipping {sorted(skipped)}")
    engine = pipelines_engine()
    status = lc.refresh(engine, key or "", list(run), log=context.log) if run else {}
    rows = _count_rows(
        engine,
        "select count(*) from serving.live_conditions where topic = any(:t)",
        {"t": list(topics)},
    )
    return _result({**status, **skipped}, {"rows_in_table_for_topics": rows})


@asset(group_name="platform", description="Verifies the warehouse role can reach Postgres.")
def warehouse_connectivity(context: AssetExecutionContext) -> MaterializeResult:
    engine = create_engine(load(DatabaseSettings).sqlalchemy_url)
    with engine.connect() as conn:
        version = conn.execute(text("select postgis_full_version()")).scalar_one()
        vector = conn.execute(
            text("select extversion from pg_extension where extname = 'vector'")
        ).scalar_one()
    context.log.info("PostGIS and pgvector available")
    return MaterializeResult(metadata={"postgis": version.split(" ")[0], "pgvector": vector})


@asset(
    group_name="live_conditions",
    retry_policy=NETWORK_RETRY,
    description="Weather alerts, extreme temperature (NWS), air quality (AirNow) and utility "
    "outages (Tavily) → serving.live_conditions, every 30 minutes.",
)
def live_conditions_fast(context: AssetExecutionContext) -> MaterializeResult:
    return _refresh_live_conditions(context, FAST_TOPICS)


@asset(
    group_name="live_conditions",
    retry_policy=NETWORK_RETRY,
    description="Radon (IEMA), flooding (NWS) and typical insurance costs (Tavily) → "
    "serving.live_conditions, daily.",
)
def live_conditions_slow(context: AssetExecutionContext) -> MaterializeResult:
    return _refresh_live_conditions(context, SLOW_TOPICS)


@asset(
    group_name="insurance",
    retry_policy=NETWORK_RETRY,
    description="NAIC Illinois average premiums + labelled marketplace estimates → "
    "serving.insurance_averages, monthly.",
)
def insurance_averages(context: AssetExecutionContext) -> MaterializeResult:
    key = _require_tavily()
    engine = pipelines_engine()
    status = ins_avg.refresh(engine, key)
    rows = _count_rows(engine, "select count(*) from serving.insurance_averages")
    return _result(status, {"rows_in_table": rows})


@asset(
    group_name="insurance",
    retry_policy=NETWORK_RETRY,
    description="Insurer groups by official Illinois market share (NAIC) → "
    "serving.insurance_providers, monthly.",
)
def insurance_providers(context: AssetExecutionContext) -> MaterializeResult:
    key = _require_tavily()
    engine = pipelines_engine()
    status = ins_prov.refresh(engine, key, log=context.log)
    rows = _count_rows(engine, "select count(*) from serving.insurance_providers")
    return _result(status, {"rows_in_table": rows})


def _scheduled(asset_def, cron: str) -> tuple:
    job = define_asset_job(
        f"{asset_def.key.to_user_string()}_job", AssetSelection.assets(asset_def)
    )
    schedule = ScheduleDefinition(
        name=f"{asset_def.key.to_user_string()}_schedule",
        job=job,
        cron_schedule=cron,
        execution_timezone=TIMEZONE,
        default_status=DefaultScheduleStatus.RUNNING,
    )
    return job, schedule


_SCHEDULED = [
    _scheduled(live_conditions_fast, FAST_CRON),
    _scheduled(live_conditions_slow, DAILY_CRON),
    _scheduled(insurance_averages, MONTHLY_CRON),
    _scheduled(insurance_providers, MONTHLY_CRON),
]

defs = Definitions(
    assets=[
        warehouse_connectivity,
        live_conditions_fast,
        live_conditions_slow,
        insurance_averages,
        insurance_providers,
    ],
    jobs=[job for job, _ in _SCHEDULED],
    schedules=[schedule for _, schedule in _SCHEDULED],
)
