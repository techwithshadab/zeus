"""dlt source/resource factory for any dataset in the registry."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import dlt
from dlt.sources import DltResource, DltSource
from zeus_core.settings import SocrataSettings, load

from zeus_pipelines.ingest.datasets import DatasetConfig
from zeus_pipelines.ingest.socrata import (
    SocrataClient,
    TimeWindow,
    build_select,
    build_where,
    flatten_row,
    raw_column_name,
    resolve_static_where,
)


def portal_domain(cfg: DatasetConfig, settings: SocrataSettings | None = None) -> str:
    settings = settings or load(SocrataSettings)
    if cfg.portal == "chicago":
        return settings.chicago_socrata_domain
    return settings.cook_county_socrata_domain


def make_client(cfg: DatasetConfig) -> SocrataClient:
    settings = load(SocrataSettings)
    token = settings.socrata_app_token.get_secret_value() if settings.socrata_app_token else None
    return SocrataClient(portal_domain(cfg, settings), token)


def _schema(name: str) -> dlt.Schema:
    """Keep raw values as text: no ISO-timestamp autodetection (typing happens in dbt)."""
    schema = dlt.Schema(name)
    schema.remove_type_detection("iso_timestamp")
    return schema


def socrata_resource(cfg: DatasetConfig, window: TimeWindow | None = None) -> DltResource:
    disposition = "replace" if cfg.strategy == "replace" else "append"
    # Declare every selected column up front (as text) so the table is created
    # complete on the first load and parallel partition loads never race on
    # ALTER TABLE ADD COLUMN when a sparse column first appears.
    columns: dict[str, Any] = {
        raw_column_name(c): {"data_type": "text", "nullable": True}
        for c in (":id", ":updated_at", *cfg.select)
    }
    columns[cfg.primary_key] = {"data_type": "text", "nullable": True}
    columns["_ingested_at"] = {"data_type": "timestamp", "nullable": False}

    def _rows(cursor_value: str | None) -> Iterator[list[dict[str, Any]]]:
        client = make_client(cfg)
        where = build_where(
            resolve_static_where(client, cfg),
            window,
            cfg.incremental_field,
            cursor_value,
        )
        ingested_at = datetime.now(UTC).isoformat()
        select = build_select(cfg)
        for page in client.iter_pages(
            cfg.dataset_id, select, where, cfg.page_size, cfg.keyset_field
        ):
            yield [flatten_row(r, ingested_at) for r in page]

    if cfg.incremental_field:
        cursor_path = raw_column_name(cfg.incremental_field)

        def gen(
            cursor: dlt.sources.incremental[str] = dlt.sources.incremental(  # noqa: B008
                cursor_path, initial_value=None, on_cursor_value_missing="include"
            ),
        ) -> Iterator[list[dict[str, Any]]]:
            yield from _rows(cursor.last_value)

    else:

        def gen() -> Iterator[list[dict[str, Any]]]:  # type: ignore[misc]
            yield from _rows(None)

    return dlt.resource(
        gen,
        name=cfg.key,
        table_name=cfg.table_name,
        write_disposition=disposition,
        columns=columns,
        max_table_nesting=0,
    )


def socrata_source(cfg: DatasetConfig, window: TimeWindow | None = None) -> DltSource:
    """A one-resource dlt source (one raw table per dataset key)."""

    def _source() -> DltResource:
        return socrata_resource(cfg, window)

    _source.__name__ = cfg.key
    return dlt.source(_source, schema=_schema(cfg.key), max_table_nesting=0)()
