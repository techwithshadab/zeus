"""Pipeline construction, post-load housekeeping and ingestion metadata.

Load strategies (no dlt ``merge``: the pipelines role cannot create the
``raw_staging`` schema that merge needs, and partitions must be safe to load in
parallel):

* ``replace``          — truncate-and-insert (small lists, boundaries, Cook County latest year).
* ``append_supersede`` — append the new/changed rows, then delete older copies of
  the same record id. Combined with a dlt incremental cursor (and, for 311 and
  crimes, a monthly partition window) this is an idempotent upsert.

Every run writes a row to ``raw._zeus_ingestion_log``; the registry of datasets is
mirrored to ``raw._zeus_dataset_registry``. dbt builds ``serving.dataset_health``
from these two tables.
"""

from __future__ import annotations

import logging
import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import dlt
from dlt.common.pipeline import LoadInfo
from sqlalchemy import text

from zeus_pipelines.db import database_url, engine
from zeus_pipelines.ingest.datasets import DATASETS, DatasetConfig
from zeus_pipelines.ingest.socrata import TimeWindow
from zeus_pipelines.ingest.source import make_client, portal_domain, socrata_source

log = logging.getLogger(__name__)

RAW_SCHEMA = "raw"

_DDL = f"""
create table if not exists {RAW_SCHEMA}._zeus_dataset_registry (
    dataset_key text primary key,
    dataset_id text not null,
    portal text not null,
    domain text not null,
    title text not null,
    id_field text not null,
    freshness_sla_hours int not null,
    updated_at timestamptz not null default now()
);
create table if not exists {RAW_SCHEMA}._zeus_ingestion_log (
    run_id uuid primary key,
    dataset_key text not null,
    dataset_id text not null,
    portal text not null,
    partition_key text,
    started_at timestamptz not null,
    finished_at timestamptz,
    status text not null check (status in ('running', 'success', 'failed')),
    rows_loaded bigint,
    rows_superseded bigint,
    table_row_count bigint,
    source_rows_updated_at timestamptz,
    load_id text,
    error text
);
create index if not exists _zeus_ingestion_log_key_idx
    on {RAW_SCHEMA}._zeus_ingestion_log (dataset_key, finished_at desc);
"""


def pipeline_name(cfg: DatasetConfig, partition_key: str | None = None) -> str:
    name = f"zeus__{cfg.key}"
    if partition_key:
        name += "__" + partition_key[:7].replace("-", "")
    return name


def make_pipeline(
    cfg: DatasetConfig, partition_key: str | None = None, *, lazy: bool = False
) -> dlt.Pipeline:
    """dlt pipeline writing to schema ``raw``.

    ``lazy=True`` is for building Dagster definitions at import time, when
    ``DATABASE_URL`` may be absent (e.g. ``dagster definitions validate`` in CI);
    every run builds a fresh pipeline with real credentials.
    """
    url = os.environ.get("DATABASE_URL") if lazy else database_url()
    return dlt.pipeline(
        pipeline_name=pipeline_name(cfg, partition_key),
        destination=dlt.destinations.postgres(credentials=url),
        dataset_name=RAW_SCHEMA,
    )


def ensure_metadata_tables() -> None:
    with engine().begin() as conn:
        conn.exec_driver_sql(_DDL)


def sync_registry() -> None:
    ensure_metadata_tables()
    rows = [
        {
            "k": d.key,
            "i": d.dataset_id,
            "p": d.portal,
            "dom": portal_domain(d),
            "t": d.title,
            "f": d.id_field,
            "s": d.freshness_sla_hours,
        }
        for d in DATASETS
    ]
    with engine().begin() as conn:
        conn.execute(
            text(
                """insert into raw._zeus_dataset_registry
                    (dataset_key, dataset_id, portal, domain, title, id_field, freshness_sla_hours)
                values (:k, :i, :p, :dom, :t, :f, :s)
                on conflict (dataset_key) do update set
                    dataset_id = excluded.dataset_id, portal = excluded.portal,
                    domain = excluded.domain, title = excluded.title,
                    id_field = excluded.id_field,
                    freshness_sla_hours = excluded.freshness_sla_hours, updated_at = now()"""
            ),
            rows,
        )


@dataclass
class RunRecord:
    cfg: DatasetConfig
    partition_key: str | None
    run_id: uuid.UUID
    started_at: datetime


def start_run(cfg: DatasetConfig, partition_key: str | None = None) -> RunRecord:
    sync_registry()
    rec = RunRecord(cfg, partition_key, uuid.uuid4(), datetime.now(UTC))
    with engine().begin() as conn:
        conn.execute(
            text(
                """insert into raw._zeus_ingestion_log
                    (run_id, dataset_key, dataset_id, portal, partition_key, started_at, status)
                values (:r, :k, :i, :p, :pk, :s, 'running')"""
            ),
            {
                "r": rec.run_id,
                "k": cfg.key,
                "i": cfg.dataset_id,
                "p": cfg.portal,
                "pk": partition_key,
                "s": rec.started_at,
            },
        )
    return rec


def fail_run(rec: RunRecord, error: BaseException) -> None:
    with engine().begin() as conn:
        conn.execute(
            text(
                """update raw._zeus_ingestion_log
                   set status = 'failed', finished_at = now(), error = :e where run_id = :r"""
            ),
            {"r": rec.run_id, "e": f"{type(error).__name__}: {error}"[:2000]},
        )


def _table_exists(conn, table: str) -> bool:
    return bool(
        conn.execute(
            text("select to_regclass(:t) is not null"), {"t": f"{RAW_SCHEMA}.{table}"}
        ).scalar_one()
    )


def finish_run(rec: RunRecord, pipeline: dlt.Pipeline, load_info: LoadInfo | None) -> dict:
    """Supersede old copies, index, count, and log a successful run."""
    cfg = rec.cfg
    table, pk = cfg.table_name, cfg.primary_key
    load_ids = list(load_info.loads_ids) if load_info else []
    trace = pipeline.last_trace
    rows_loaded = 0
    if trace and trace.last_normalize_info:
        rows_loaded = int(trace.last_normalize_info.row_counts.get(table, 0))
    superseded = 0
    with engine().begin() as conn:
        # Serialize post-load work per table: parallel partition loads otherwise deadlock
        # (CREATE INDEX's ShareLock vs. another partition's DELETE).
        conn.execute(
            text("select pg_advisory_xact_lock(hashtext(:t))"), {"t": f"{RAW_SCHEMA}.{table}"}
        )
        exists = _table_exists(conn, table)
        has_index = exists and conn.execute(
            text("select to_regclass(:i) is not null"), {"i": f'{RAW_SCHEMA}."{table}__pk_idx"'}
        ).scalar_one()
        if exists and not has_index:
            conn.exec_driver_sql(
                f'create index if not exists "{table}__pk_idx" on {RAW_SCHEMA}."{table}" ("{pk}")'
            )
        if exists and cfg.strategy == "append_supersede" and load_ids:
            res = conn.execute(
                text(
                    f"""delete from {RAW_SCHEMA}."{table}" old
                        using {RAW_SCHEMA}."{table}" new
                        where new._dlt_load_id = any(:ids)
                          and old."{pk}" = new."{pk}"
                          and old._dlt_load_id <> all(:ids)"""  # noqa: S608
                ),
                {"ids": load_ids},
            )
            superseded = res.rowcount or 0
        total = (
            conn.execute(text(f'select count(*) from {RAW_SCHEMA}."{table}"')).scalar_one()  # noqa: S608
            if exists
            else 0
        )
    try:
        src_updated = make_client(cfg).rows_updated_at(cfg.dataset_id)
    except Exception:  # noqa: BLE001 - metadata is best-effort
        src_updated = None
    with engine().begin() as conn:
        conn.execute(
            text(
                """update raw._zeus_ingestion_log set
                    status = 'success', finished_at = now(), rows_loaded = :rl,
                    rows_superseded = :rs, table_row_count = :tc,
                    source_rows_updated_at = :su, load_id = :lid
                    where run_id = :r"""
            ),
            {
                "r": rec.run_id,
                "rl": rows_loaded,
                "rs": superseded,
                "tc": total,
                "su": src_updated,
                "lid": ",".join(load_ids) or None,
            },
        )
    summary = {
        "dataset_key": cfg.key,
        "partition": rec.partition_key,
        "rows_loaded": rows_loaded,
        "rows_superseded": superseded,
        "table_row_count": int(total),
    }
    log.info("ingested %s", summary)
    return summary


def run_dataset(
    cfg: DatasetConfig, window: TimeWindow | None = None, partition_key: str | None = None
) -> dict:
    """Run one dataset (or one partition) outside Dagster — used by the CLI."""
    rec = start_run(cfg, partition_key)
    pipeline = make_pipeline(cfg, partition_key)
    # A killed run leaves extracted-but-unloaded packages behind; never load those.
    pipeline.drop_pending_packages()
    try:
        load_info = pipeline.run(socrata_source(cfg, window))
        load_info.raise_on_failed_jobs()
    except BaseException as exc:
        fail_run(rec, exc)
        raise
    return finish_run(rec, pipeline, load_info)
