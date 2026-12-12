"""Reusable Socrata (SODA 2.x) source for dlt.

* Paging: ``$order=:id`` + ``$limit``/``$offset`` (stable order; ``:id`` keyset
  comparisons are rejected by the current SODA engine).
* Auth: ``X-App-Token`` header from ``SOCRATA_APP_TOKEN`` (via ``SocrataSettings``).
* Retries with exponential backoff on 429 / 5xx / connection errors.
* Server-side ``$where`` = static filter AND time window AND incremental cursor.
* Raw rows are kept as text: nested values (GeoJSON, location objects) are
  serialised to JSON strings; typing happens in dbt ``clean``.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

import requests

from zeus_pipelines.ingest.datasets import DatasetConfig

log = logging.getLogger(__name__)

SYSTEM_ID = ":id"
SYSTEM_UPDATED_AT = ":updated_at"
RENAMES = {SYSTEM_ID: "_socrata_id", SYSTEM_UPDATED_AT: "_socrata_updated_at"}
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


# --------------------------------------------------------------------------- pure helpers


def soql_literal(value: str | date | datetime) -> str:
    """Quote a value as a SoQL string literal (floating timestamps for dates)."""
    if isinstance(value, datetime):
        value = value.replace(tzinfo=None).isoformat(timespec="seconds")
    elif isinstance(value, date):
        value = f"{value.isoformat()}T00:00:00"
    else:
        value = str(value)
        if value.endswith("Z"):  # SoQL floating timestamps don't take a zone suffix
            value = value[:-1]
    return "'" + value.replace("'", "''") + "'"


def field_ref(name: str) -> str:
    """Reference a column in SoQL (plain identifiers and ``:system`` fields only)."""
    if not (name.startswith(":") and name[1:].isidentifier()) and not name.isidentifier():
        raise ValueError(f"unsafe SoQL field name {name!r}")
    return name


def raw_column_name(name: str) -> str:
    """Name a Socrata field gets in the raw table (dlt mangles trailing underscores)."""
    name = RENAMES.get(name, name)
    if name.startswith("_"):
        return name
    return name.rstrip("_") or name


@dataclass(frozen=True)
class TimeWindow:
    field: str
    start: date | datetime | None = None
    end: date | datetime | None = None  # exclusive

    def clause(self) -> str | None:
        parts = []
        if self.start is not None:
            parts.append(f"{field_ref(self.field)} >= {soql_literal(self.start)}")
        if self.end is not None:
            parts.append(f"{field_ref(self.field)} < {soql_literal(self.end)}")
        return " AND ".join(parts) or None


def build_where(
    static: str | None = None,
    window: TimeWindow | None = None,
    incremental_field: str | None = None,
    incremental_value: str | None = None,
    extra: str | None = None,
) -> str | None:
    """AND together every server-side filter, each parenthesised."""
    clauses: list[str] = []
    if static:
        clauses.append(static)
    if window and (w := window.clause()):
        clauses.append(w)
    if incremental_field and incremental_value:
        clauses.append(f"{field_ref(incremental_field)} >= {soql_literal(incremental_value)}")
    if extra:
        clauses.append(extra)
    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return " AND ".join(f"({c})" for c in clauses)


def build_select(cfg: DatasetConfig) -> str:
    """Always include the Socrata row id and update time for provenance."""
    if not cfg.select:
        return ":*, *"
    cols = [SYSTEM_ID, SYSTEM_UPDATED_AT]
    cols += [c for c in cfg.select if c not in cols]
    return ", ".join(field_ref(c) for c in cols)


def page_params(
    select: str, where: str | None, limit: int, offset: int, order: str = SYSTEM_ID
) -> dict[str, str]:
    params = {"$select": select, "$order": order, "$limit": str(limit), "$offset": str(offset)}
    if where:
        params["$where"] = where
    return params


def flatten_row(row: Mapping[str, Any], ingested_at: str) -> dict[str, Any]:
    """Rename system fields, serialise nested values, drop computed regions."""
    out: dict[str, Any] = {}
    for key, value in row.items():
        if key.startswith(":@computed_region"):
            continue
        if key.startswith(":") and key not in RENAMES:
            continue
        name = raw_column_name(key)
        if isinstance(value, dict | list):
            value = json.dumps(value, separators=(",", ":"))
        elif isinstance(value, bool):
            value = "true" if value else "false"
        elif value is not None and not isinstance(value, str):
            value = str(value)
        out[name] = value
    out["_ingested_at"] = ingested_at
    return out


def resource_url(domain: str, dataset_id: str) -> str:
    return f"https://{domain}/resource/{dataset_id}.json"


def record_url(domain: str, dataset_id: str, id_field: str, record_id: str) -> str:
    return f"{resource_url(domain, dataset_id)}?{id_field}={record_id}"


# --------------------------------------------------------------------------- HTTP client


class SocrataError(RuntimeError):
    pass


class SocrataClient:
    def __init__(
        self,
        domain: str,
        app_token: str | None,
        *,
        timeout: float = 300.0,
        max_retries: int = 6,
        backoff_base: float = 2.0,
        session: requests.Session | None = None,
        sleep=time.sleep,
    ) -> None:
        self.domain = domain
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self._sleep = sleep
        self.session = session or requests.Session()
        self.session.headers.update({"Accept": "application/json", "User-Agent": "zeus-pipelines"})
        if app_token:
            self.session.headers["X-App-Token"] = app_token

    def get_json(self, path: str, params: Mapping[str, str] | None = None) -> Any:
        url = f"https://{self.domain}{path}"
        attempt = 0
        while True:
            try:
                resp = self.session.get(url, params=params, timeout=self.timeout)
            except (requests.ConnectionError, requests.Timeout) as exc:
                err: str = f"{type(exc).__name__}"
                status = None
            else:
                status = resp.status_code
                if status == 200:
                    return resp.json()
                err = f"HTTP {status}: {resp.text[:300]}"
                if status not in RETRY_STATUSES:
                    raise SocrataError(f"{url} failed: {err}")
            attempt += 1
            if attempt > self.max_retries:
                raise SocrataError(f"{url} failed after {self.max_retries} retries: {err}")
            delay = min(self.backoff_base**attempt, 120.0)
            log.warning("socrata %s (%s); retry %d in %.0fs", url, err, attempt, delay)
            self._sleep(delay)

    def query(self, dataset_id: str, params: Mapping[str, str]) -> list[dict[str, Any]]:
        return self.get_json(f"/resource/{dataset_id}.json", params)

    def metadata(self, dataset_id: str) -> dict[str, Any]:
        return self.get_json(f"/api/views/{dataset_id}.json")

    def rows_updated_at(self, dataset_id: str) -> datetime | None:
        ts = self.metadata(dataset_id).get("rowsUpdatedAt")
        return datetime.fromtimestamp(int(ts), tz=UTC) if ts else None

    def latest_value(self, dataset_id: str, field: str, where: str | None) -> str | None:
        params = {"$select": f"max({field}) AS v"}
        if where:
            params["$where"] = where
        rows = self.query(dataset_id, params)
        return rows[0].get("v") if rows else None

    def iter_pages(
        self,
        dataset_id: str,
        select: str,
        where: str | None,
        page_size: int,
        keyset_field: str | None = None,
    ) -> Iterator[list[dict[str, Any]]]:
        if keyset_field:
            yield from self._iter_keyset(dataset_id, select, where, page_size, keyset_field)
            return
        offset = 0
        while True:
            rows = self.query(dataset_id, page_params(select, where, page_size, offset))
            if rows:
                yield rows
            if len(rows) < page_size:
                return
            offset += page_size


    def _iter_keyset(
        self, dataset_id: str, select: str, where: str | None, page_size: int, key: str
    ) -> Iterator[list[dict[str, Any]]]:
        last: str | None = None
        while True:
            after = f"{field_ref(key)} > {soql_literal(last)}" if last is not None else None
            params = page_params(select, build_where(where, extra=after), page_size, 0, order=key)
            params.pop("$offset")
            rows = self.query(dataset_id, params)
            if rows:
                yield rows
            if len(rows) < page_size:
                return
            last = rows[-1].get(key)
            if last is None:
                raise SocrataError(f"keyset field {key!r} missing from page; include it in select")


def resolve_static_where(client: SocrataClient, cfg: DatasetConfig) -> str | None:
    """Static filter, plus ``year = max(year)`` for 'latest year' datasets."""
    where = cfg.where
    if cfg.latest_year_field:
        latest = client.latest_value(cfg.dataset_id, cfg.latest_year_field, cfg.where)
        if latest is None:
            raise SocrataError(f"{cfg.key}: could not determine latest {cfg.latest_year_field}")
        year = str(int(float(latest)))
        where = build_where(where, extra=f"{cfg.latest_year_field} = {year}")
    return where
