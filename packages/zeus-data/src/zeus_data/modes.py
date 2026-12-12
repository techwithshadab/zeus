"""DATA_MODE dispatch (ADR-0008): ``warehouse`` | ``live`` | ``auto`` (default ``live``).

The public functions keep their signature ``fn(conn, ...)``; ``@data_mode(name)`` picks the
source per call:

* ``warehouse`` — the original ``serving.*`` query.
* ``live`` — the Socrata twin in ``zeus_data.realtime`` (``conn`` is ignored, may be ``None``).
* ``auto`` — the warehouse when its serving table(s) exist (``to_regclass``) and every
  required dataset is ``fresh`` in ``serving.dataset_health``; otherwise live. A warehouse
  error falls back to live (and a live outage falls back to an existing warehouse table).
  Warehouse work runs inside a SAVEPOINT that is rolled back on failure, so a failed query
  never poisons the caller's connection.
"""

from __future__ import annotations

import functools
import importlib
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import text
from zeus_core.settings import DataMode

from zeus_data import registry
from zeus_data.models import ErrorResult

log = logging.getLogger("zeus_data.modes")

SERVING_TABLES: dict[str, tuple[str, ...]] = {
    "resolve_location": ("serving.address_index",),
    "get_building_dossier": ("serving.building_dossier", "serving.parcel_summary"),
    "get_area_profile": ("serving.area_profile", "serving.citywide_summary"),
    "get_area_crime_facts": ("serving.area_crime_facts",),
}
_LIVE_IMPL = {
    "resolve_location": ("zeus_data.realtime.location", "resolve_location_live"),
    "get_building_dossier": ("zeus_data.realtime.building", "get_building_dossier_live"),
    "get_area_profile": ("zeus_data.realtime.area", "get_area_profile_live"),
    "get_area_crime_facts": ("zeus_data.realtime.area", "get_area_crime_facts_live"),
}
#: Warehouse error codes that make ``auto`` try live instead.
_FALLBACK_CODES = frozenset({"database_error", "timeout", "internal_error", "not_found"})
_LIVE_OUTAGE_CODES = frozenset({"timeout", "upstream_error", "internal_error"})

_override: DataMode | None = None


def current_mode() -> DataMode:
    if _override is not None:
        return _override
    from zeus_data.realtime.client import mode_settings

    return mode_settings().data_mode


@contextmanager
def override_mode(mode: DataMode | str | None) -> Iterator[None]:
    """Force a mode (tests / scripts)."""
    global _override
    previous = _override
    _override = DataMode(mode) if mode is not None else None
    try:
        yield
    finally:
        _override = previous


def is_mode_dispatched(fn: Callable[..., Any]) -> bool:
    return hasattr(fn, "warehouse")


def needs_connection(fn: Callable[..., Any]) -> bool:
    """False when ``fn`` will not touch the database (DATA_MODE=live)."""
    return not (is_mode_dispatched(fn) and current_mode() is DataMode.LIVE)


def _live(name: str) -> Callable[..., Any]:
    module, attr = _LIVE_IMPL[name]
    return getattr(importlib.import_module(module), attr)


def _tag(result: Any, mode: str) -> Any:
    if not isinstance(result, ErrorResult) and hasattr(result, "source_mode"):
        result.source_mode = mode
    return result


def _probe(conn: Any, name: str) -> tuple[bool, bool]:
    """(tables exist, warehouse ready) — inside a savepoint."""
    tables = SERVING_TABLES[name]
    try:
        with conn.begin_nested():
            exists = all(
                conn.execute(text("select to_regclass(:t) is not null"), {"t": t}).scalar()
                for t in (*tables, "serving.dataset_health")
            )
            if not exists:
                return False, False
            keys = list(registry.REQUIRED[name])
            rows = dict(
                conn.execute(
                    text(
                        "select dataset_key, status from serving.dataset_health "
                        "where dataset_key = any(:k)"
                    ),
                    {"k": keys},
                ).all()
            )
            return True, all(rows.get(k) == "fresh" for k in keys)
    except Exception:  # noqa: BLE001 — probing must never break the call
        log.info("warehouse probe failed for %s; using live", name)
        return False, False


class _Failed(Exception):
    def __init__(self, result: Any) -> None:
        self.result = result


def _warehouse_safely(fn: Callable[..., Any], conn: Any, *args: Any, **kwargs: Any) -> Any:
    try:
        with conn.begin_nested():
            result = fn(conn, *args, **kwargs)
            if isinstance(result, ErrorResult):
                raise _Failed(result)  # roll the savepoint back
            return result
    except _Failed as f:
        return f.result
    except Exception:  # noqa: BLE001
        from zeus_data._common import error

        return error("database_error", "The data store is unavailable right now.")


def data_mode(name: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def deco(warehouse_fn: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(warehouse_fn)
        def wrapper(conn: Any, *args: Any, timeout_seconds: float | None = None, **kw: Any):
            mode = current_mode()
            if mode is DataMode.WAREHOUSE:
                if conn is None:
                    from zeus_data._common import error

                    return error(
                        "database_error",
                        "The data warehouse is not reachable (DATA_MODE=warehouse).",
                    )
                return _tag(
                    warehouse_fn(conn, *args, timeout_seconds=timeout_seconds, **kw), "warehouse"
                )
            live_fn = _live(name)
            if mode is DataMode.LIVE or conn is None:
                return live_fn(*args, timeout_seconds=timeout_seconds, **kw)
            exists, ready = _probe(conn, name)
            if ready:
                res = _warehouse_safely(
                    warehouse_fn, conn, *args, timeout_seconds=timeout_seconds, **kw
                )
                if not (isinstance(res, ErrorResult) and res.error.code in _FALLBACK_CODES):
                    return _tag(res, "warehouse")
                live = live_fn(*args, timeout_seconds=timeout_seconds, **kw)
                return res if isinstance(live, ErrorResult) else live
            live = live_fn(*args, timeout_seconds=timeout_seconds, **kw)
            if exists and isinstance(live, ErrorResult) and live.error.code in _LIVE_OUTAGE_CODES:
                res = _warehouse_safely(
                    warehouse_fn, conn, *args, timeout_seconds=timeout_seconds, **kw
                )
                if not isinstance(res, ErrorResult):
                    return _tag(res, "warehouse")
            return live

        wrapper.warehouse = warehouse_fn  # type: ignore[attr-defined]
        return wrapper

    return deco
