"""Dataset health: ingestion freshness of every curated source."""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Connection

from zeus_data._common import apply_statement_timeout, guarded, is_degraded
from zeus_data.models import DataHealth, DatasetHealthResult, DatasetHealthRow


@guarded
def list_dataset_health(
    conn: Connection, *, timeout_seconds: float | None = None
) -> DatasetHealthResult:
    """All rows of ``serving.dataset_health``."""
    apply_statement_timeout(conn, timeout_seconds)
    rows = [
        DatasetHealthRow(**dict(r))
        for r in conn.execute(
            text(
                "select dataset_key, dataset_id, portal, last_ingested_at, "
                "source_rows_updated_at, row_count, freshness_sla_hours, status "
                "from serving.dataset_health order by dataset_key"
            )
        ).mappings()
    ]
    health = [
        DataHealth(dataset_key=r.dataset_key, status=r.status, last_ingested_at=r.last_ingested_at)
        for r in rows
    ]
    return DatasetHealthResult(
        datasets=rows, citations=[], data_health=health, degraded=is_degraded(health)
    )
