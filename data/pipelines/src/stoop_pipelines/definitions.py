"""Dagster code location for Stoop's data platform.

Slice 0 ships an empty-but-valid location plus a connectivity asset check.
Slice 1 adds: dlt Socrata/Cook County ingestion assets (monthly partitions),
dbt clean/serving assets, AI-Ready contracts, freshness checks, and sensors
for Watches and Signals.
"""

from __future__ import annotations

from dagster import AssetExecutionContext, Definitions, MaterializeResult, asset
from sqlalchemy import create_engine, text
from stoop_core.settings import DatabaseSettings, load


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
    return MaterializeResult(
        metadata={"postgis": version.split(" ")[0], "pgvector": vector}
    )


defs = Definitions(assets=[warehouse_connectivity])
