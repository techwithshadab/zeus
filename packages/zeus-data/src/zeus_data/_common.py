"""Shared plumbing: error mapping, statement timeouts, health and citations."""

from __future__ import annotations

import functools
import json
import logging
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from zeus_data import registry
from zeus_data.models import Citation, DataHealth, ErrorDetail, ErrorResult

log = logging.getLogger("zeus_data")


class ToolError(Exception):
    """Raised inside query functions; converted to ``ErrorResult`` at the boundary."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def error(code: str, message: str) -> ErrorResult:
    return ErrorResult(error=ErrorDetail(code=code, message=message))  # type: ignore[arg-type]


def _is_query_canceled(exc: DBAPIError) -> bool:
    return getattr(exc.orig, "sqlstate", None) == "57014"  # query_canceled


def guarded[**P, R](fn: Callable[P, R]) -> Callable[P, R | ErrorResult]:
    """Never let an exception escape a public function: return ``{error:{code,message}}``."""

    @functools.wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R | ErrorResult:
        try:
            return fn(*args, **kwargs)
        except ToolError as exc:
            return error(exc.code, exc.message)
        except DBAPIError as exc:
            if _is_query_canceled(exc):
                return error("timeout", "The data query took too long and was cancelled.")
            log.warning("database error in %s: %s", fn.__name__, type(exc.orig).__name__)
            return error("database_error", "The data store is unavailable right now.")
        except SQLAlchemyError as exc:
            log.warning("database error in %s: %s", fn.__name__, type(exc).__name__)
            return error("database_error", "The data store is unavailable right now.")
        except Exception:  # noqa: BLE001 — contract: errors are values, not stack traces
            log.exception("unexpected error in %s", fn.__name__)
            return error("internal_error", "Something went wrong while fetching data.")

    return wrapper


def apply_statement_timeout(conn: Connection, timeout_seconds: float | None) -> None:
    """Bound every query by TOOL_TIMEOUT_SECONDS (transaction-local).

    Also the entry guard of every DB-backed function: no connection (warehouse unreachable)
    is a clean ``database_error`` value, not an ``internal_error``.
    """
    if conn is None:
        raise ToolError("database_error", "The data store is unavailable right now.")
    if timeout_seconds is None:
        return
    ms = max(1, int(timeout_seconds * 1000))
    conn.execute(text("select set_config('statement_timeout', :v, true)"), {"v": f"{ms}ms"})


# --------------------------------------------------------------------------- health


def load_health(conn: Connection, keys: Iterable[str]) -> list[DataHealth]:
    keys = list(dict.fromkeys(keys))
    rows = conn.execute(
        text(
            "select dataset_key, status, last_ingested_at from serving.dataset_health "
            "where dataset_key = any(:keys)"
        ),
        {"keys": keys},
    ).mappings()
    found = {r["dataset_key"]: r for r in rows}
    out: list[DataHealth] = []
    for key in keys:
        r = found.get(key)
        if r is None:
            # No health row = we cannot vouch for freshness => degraded.
            out.append(DataHealth(dataset_key=key, status="degraded", last_ingested_at=None))
        else:
            out.append(
                DataHealth(
                    dataset_key=key, status=r["status"], last_ingested_at=r["last_ingested_at"]
                )
            )
    return out


def is_degraded(health: Iterable[DataHealth]) -> bool:
    return any(h.status != "fresh" for h in health)


# --------------------------------------------------------------------------- citations


def _as_datetime(value: Any) -> datetime | None:
    if value is None or isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def citation(
    dataset_key: str,
    *,
    record_ids: Iterable[str | None] | None = None,
    as_of: Any = None,
) -> Citation:
    ds = registry.get(dataset_key)
    ids = None
    if record_ids is not None:
        ids = list(dict.fromkeys(str(r) for r in record_ids if r))
        ids = ids or None
    url = ds.record_url(ids[0]) if ids and len(ids) == 1 else ds.page_url
    return Citation(
        dataset_key=ds.key,
        dataset_id=ds.dataset_id,
        title=ds.title,
        url=url,
        record_ids=ids,
        as_of=_as_datetime(as_of),
    )


def as_of_for(
    key: str, health: Iterable[DataHealth], freshness: Mapping[str, Any] | None = None
) -> Any:
    """Prefer the row's own ``source_freshness`` stamp, else the health table's."""
    if freshness and freshness.get(key):
        return freshness[key]
    for h in health:
        if h.dataset_key == key:
            return h.last_ingested_at
    return None


def parse_json(value: Any, default: Any) -> Any:
    if value is None:
        return default
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return default
    return value


def collapse_same_address(status: str, candidates: list) -> tuple[str, str | None]:
    """Several tax parcels at ONE street address (e.g. a large building on multiple PINs) is not
    a real ambiguity for a Resident: City records match by address, so resolve to the first
    (most authoritative) candidate and mention the related parcels.
    """
    if status != "ambiguous" or len(candidates) < 2:
        return status, None

    def addr(c):  # model object or dict
        return getattr(c, "normalized_address", None) or (
            c.get("normalized_address") if isinstance(c, dict) else None
        )

    first = addr(candidates[0])
    if first and all(addr(c) == first for c in candidates[1:]):
        n = len(candidates)
        return "resolved", (
            f"This address covers {n} tax parcels; using the main record. "
            "City records (violations, permits, 311) are matched by address."
        )
    return status, None
