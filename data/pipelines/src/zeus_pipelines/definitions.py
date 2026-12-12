"""Dagster code location for Zeus's data platform (slice 1: Housing data pipeline).

* One dlt asset per curated dataset (registry: ``zeus_pipelines.ingest.datasets``),
  keyed ``raw/<dataset_key>`` so dbt sources line up for lineage.
* 311 and crimes are monthly-partitioned (one dlt pipeline + state per month), so
  backfills run in parallel; each run is an incremental, idempotent upsert.
* dbt ``build`` (clean + serving models, AI-Ready tests as asset checks).
* Schedules (America/Chicago): recent 311/crime partitions daily 04:00, Cook County
  weekly Sunday 03:00, City datasets + dbt build daily 05:00.
"""

# NB: no `from __future__ import annotations` — Dagster inspects context annotations.
from datetime import date

from dagster import (
    AssetExecutionContext,
    AssetKey,
    AssetSelection,
    AssetSpec,
    BackfillPolicy,
    DefaultScheduleStatus,
    Definitions,
    MaterializeResult,
    MonthlyPartitionsDefinition,
    RunRequest,
    ScheduleDefinition,
    ScheduleEvaluationContext,
    asset,
    define_asset_job,
    schedule,
)
from dagster_dbt import DbtCliResource, DbtProject, dbt_assets
from dagster_dlt import DagsterDltResource, DagsterDltTranslator, dlt_assets
from dagster_dlt.translator import DltResourceTranslatorData
from sqlalchemy import create_engine, text
from zeus_core.settings import DatabaseSettings, load

from zeus_pipelines.db import ensure_dbt_env
from zeus_pipelines.ingest.datasets import DATASETS, DatasetConfig
from zeus_pipelines.ingest.runner import fail_run, finish_run, make_pipeline, start_run
from zeus_pipelines.ingest.source import socrata_source
from zeus_pipelines.ingest.windows import month_window
from zeus_pipelines.paths import dbt_project_dir

TIMEZONE = "America/Chicago"


# --------------------------------------------------------------------------- platform


@asset(group_name="platform", description="Verifies the warehouse role can reach Postgres.")
def warehouse_connectivity(context: AssetExecutionContext) -> MaterializeResult:
    db = load(DatabaseSettings)
    engine = create_engine(db.sqlalchemy_url)
    with engine.connect() as conn:
        version = conn.execute(text("select postgis_full_version()")).scalar_one()
        vector = conn.execute(
            text("select extversion from pg_extension where extname = 'vector'")
        ).scalar_one()
    context.log.info("PostGIS and pgvector available")
    return MaterializeResult(metadata={"postgis": version.split(" ")[0], "pgvector": vector})


# --------------------------------------------------------------------------- dlt ingestion


class ZeusDltTranslator(DagsterDltTranslator):
    def __init__(self, cfg: DatasetConfig) -> None:
        self.cfg = cfg

    def get_asset_spec(self, data: DltResourceTranslatorData) -> AssetSpec:
        spec = super().get_asset_spec(data)
        cfg = self.cfg
        return spec.replace_attributes(
            key=AssetKey(["raw", cfg.table_name]),
            deps=[],
            group_name=f"raw_{cfg.portal}",
            description=f"{cfg.title} ({cfg.dataset_id}) loaded into raw.{cfg.table_name}.",
        ).merge_attributes(
            metadata={
                "dataset_id": cfg.dataset_id,
                "portal": cfg.portal,
                "strategy": cfg.strategy,
                "freshness_sla_hours": cfg.freshness_sla_hours,
            },
            tags={"zeus/portal": cfg.portal},
        )


def partitions_for(cfg: DatasetConfig) -> MonthlyPartitionsDefinition | None:
    if cfg.partitioning is None:
        return None
    # end_offset=1 includes the current (incomplete) month.
    return MonthlyPartitionsDefinition(
        start_date=cfg.partitioning.start.isoformat(), end_offset=1, timezone=TIMEZONE
    )


def build_dlt_asset(cfg: DatasetConfig):
    partitions_def = partitions_for(cfg)

    @dlt_assets(
        dlt_source=socrata_source(cfg),
        dlt_pipeline=make_pipeline(cfg, lazy=True),
        name=f"ingest__{cfg.key}",
        dagster_dlt_translator=ZeusDltTranslator(cfg),
        partitions_def=partitions_def,
        # one run per partition => backfills fan out in parallel
        backfill_policy=BackfillPolicy.multi_run(1) if partitions_def else None,
        op_tags={"zeus/dataset": cfg.key},
    )
    def _ingest(context: AssetExecutionContext, dlt: DagsterDltResource):
        partition_key = context.partition_key if partitions_def else None
        window = month_window(cfg, date.fromisoformat(partition_key)) if partition_key else None
        rec = start_run(cfg, partition_key)
        pipeline = make_pipeline(cfg, partition_key)
        try:
            yield from dlt.run(
                context=context,
                dlt_source=socrata_source(cfg, window),
                dlt_pipeline=pipeline,
                dagster_dlt_translator=ZeusDltTranslator(cfg),
            )
        except BaseException as exc:
            fail_run(rec, exc)
            raise
        summary = finish_run(rec, pipeline, pipeline.last_trace.last_load_info)
        context.log.info(f"ingestion summary: {summary}")

    return _ingest


DLT_ASSETS = {cfg.key: build_dlt_asset(cfg) for cfg in DATASETS}


# --------------------------------------------------------------------------- dbt


ensure_dbt_env()
DBT_PROJECT = DbtProject(project_dir=dbt_project_dir(), profiles_dir=dbt_project_dir())
DBT_PROJECT.prepare_if_dev()
if not DBT_PROJECT.manifest_path.exists():
    # e.g. a fresh checkout: `dbt parse` needs no database connection.
    DBT_PROJECT.preparer.prepare(DBT_PROJECT)


@dbt_assets(manifest=DBT_PROJECT.manifest_path, project=DBT_PROJECT, name="zeus_dbt")
def zeus_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
    ensure_dbt_env()
    yield from dbt.cli(["build"], context=context).stream()


# --------------------------------------------------------------------------- jobs & schedules

PARTITIONED = [cfg for cfg in DATASETS if cfg.partitioning]
CITY_UNPARTITIONED = [c for c in DATASETS if c.portal == "chicago" and not c.partitioning]
COOK_COUNTY = [c for c in DATASETS if c.portal == "cook_county"]


def _keys(cfgs: list[DatasetConfig]) -> list[AssetKey]:
    return [AssetKey(["raw", c.table_name]) for c in cfgs]


daily_refresh_job = define_asset_job(
    "daily_refresh",
    selection=AssetSelection.assets(*_keys(CITY_UNPARTITIONED))
    | AssetSelection.assets(zeus_dbt_assets),
    description="City datasets (incremental / replace) followed by dbt build.",
)

cook_county_job = define_asset_job(
    "cook_county_refresh",
    selection=AssetSelection.assets(*_keys(COOK_COUNTY)),
    description="Cook County Assessor + address points, latest year.",
)

partition_jobs = {
    cfg.key: define_asset_job(
        f"ingest_{cfg.key}_partitions",
        selection=AssetSelection.assets(AssetKey(["raw", cfg.table_name])),
        partitions_def=partitions_for(cfg),
        description=f"Monthly partitions of {cfg.title}.",
    )
    for cfg in PARTITIONED
}


def _recent_partitions_schedule(cfg: DatasetConfig, months: int = 2):
    job = partition_jobs[cfg.key]
    partitions_def = partitions_for(cfg)
    assert partitions_def is not None

    @schedule(
        name=f"{cfg.key}_recent_partitions",
        job=job,
        cron_schedule="0 4 * * *",
        execution_timezone=TIMEZONE,
        default_status=DefaultScheduleStatus.RUNNING,
        description=f"Re-ingest the latest {months} monthly partitions of {cfg.key} (incremental).",
    )
    def _sched(context: ScheduleEvaluationContext):
        keys = partitions_def.get_partition_keys(current_time=context.scheduled_execution_time)
        for key in keys[-months:]:
            yield RunRequest(run_key=f"{cfg.key}:{key}:{context.scheduled_execution_time:%Y%m%d}",
                             partition_key=key)

    return _sched


schedules = [
    ScheduleDefinition(
        job=daily_refresh_job,
        cron_schedule="0 5 * * *",
        execution_timezone=TIMEZONE,
        default_status=DefaultScheduleStatus.RUNNING,
    ),
    ScheduleDefinition(
        job=cook_county_job,
        cron_schedule="0 3 * * 0",
        execution_timezone=TIMEZONE,
        default_status=DefaultScheduleStatus.RUNNING,
    ),
    *[_recent_partitions_schedule(cfg) for cfg in PARTITIONED],
]


defs = Definitions(
    assets=[warehouse_connectivity, *DLT_ASSETS.values(), zeus_dbt_assets],
    jobs=[daily_refresh_job, cook_county_job, *partition_jobs.values()],
    schedules=schedules,
    resources={
        "dlt": DagsterDltResource(),
        "dbt": DbtCliResource(project_dir=DBT_PROJECT, profiles_dir=str(dbt_project_dir())),
    },
)
