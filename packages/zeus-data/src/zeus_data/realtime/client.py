"""Socrata plumbing for DATA_MODE=live/auto: one pooled httpx client, retries, a TTL cache
and a small thread pool so a function's independent portal calls run concurrently.

Every query is a server-side SoQL request (``$select``/``$where``/``$group``/``$limit``);
nothing here downloads a whole dataset.
"""

from __future__ import annotations

import functools
import logging
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import wait as wait_futures
from datetime import UTC, datetime
from typing import Any

import httpx
from pydantic import BaseModel
from zeus_core.settings import DataModeSettings, SocrataSettings, load

from zeus_data._common import ToolError
from zeus_data.registry import Dataset, Portal

log = logging.getLogger("zeus_data.realtime")

DEFAULT_TIMEOUT_SECONDS = 15.0
#: Attempts per request (1 + retries) on 429 / 5xx / transport errors.
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = 0.3
MAX_ROWS = 5000
_RETRY_STATUS = frozenset({429, 500, 502, 503, 504})

_lock = threading.Lock()
_client: httpx.Client | None = None
_client_override: httpx.Client | None = None
_pool = ThreadPoolExecutor(max_workers=16, thread_name_prefix="zeus-socrata")


# --------------------------------------------------------------------------- settings


@functools.lru_cache(maxsize=1)
def socrata_settings() -> SocrataSettings:
    return load(SocrataSettings)


@functools.lru_cache(maxsize=1)
def mode_settings() -> DataModeSettings:
    return load(DataModeSettings)


def reset_settings() -> None:
    """Re-read DATA_MODE / DATA_LIVE_CACHE_SECONDS / SOCRATA_* from the environment."""
    socrata_settings.cache_clear()
    mode_settings.cache_clear()


def set_http_client(client: httpx.Client | None) -> None:
    """Inject an httpx client (tests use ``httpx.MockTransport``); ``None`` restores the default."""
    global _client_override
    _client_override = client


def _http() -> httpx.Client:
    global _client
    if _client_override is not None:
        return _client_override
    with _lock:
        if _client is None:
            _client = httpx.Client(
                follow_redirects=False,
                limits=httpx.Limits(max_connections=32, max_keepalive_connections=16),
                headers={"Accept": "application/json", "User-Agent": "zeus-data/live"},
            )
        return _client


def _domain(ds: Dataset) -> str:
    s = socrata_settings()
    return s.chicago_socrata_domain if ds.portal is Portal.CHICAGO else s.cook_county_socrata_domain


def now() -> datetime:
    return datetime.now(UTC)


# --------------------------------------------------------------------------- SoQL


_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def lit(value: str) -> str:
    """A SoQL string literal: single quotes doubled, control characters dropped.

    Every user-derived value that reaches a ``$where`` MUST go through this (or be an int /
    float formatted by the caller); there is no other escaping layer.
    """
    return "'" + _CONTROL.sub("", str(value)).replace("'", "''") + "'"


class Deadline:
    """Overall time budget of one public function (TOOL_TIMEOUT_SECONDS)."""

    def __init__(self, seconds: float | None) -> None:
        self.seconds = float(seconds or DEFAULT_TIMEOUT_SECONDS)
        self._end = time.monotonic() + self.seconds

    def remaining(self) -> float:
        return self._end - time.monotonic()


def query(
    ds: Dataset,
    params: Mapping[str, str | int],
    deadline: Deadline,
) -> list[dict[str, Any]]:
    """Run one SoQL query; raise ``ToolError`` (timeout / upstream_error / invalid_query)."""
    p = {k if k.startswith("$") else f"${k}": str(v) for k, v in params.items()}
    p.setdefault("$limit", str(MAX_ROWS))
    headers: dict[str, str] = {}
    token = socrata_settings().socrata_app_token
    if token is not None and token.get_secret_value().strip():
        headers["X-App-Token"] = token.get_secret_value().strip()
    url = ds.resource_url(_domain(ds))

    last_error = "The open-data portal could not be reached."
    for attempt in range(MAX_ATTEMPTS):
        remaining = deadline.remaining()
        if remaining <= 0.05:
            raise ToolError(
                "timeout", f"The open-data portal did not answer within {deadline.seconds:g}s."
            )
        try:
            resp = _http().get(url, params=p, headers=headers, timeout=remaining)
        except httpx.TimeoutException:
            raise ToolError(
                "timeout", f"The open-data portal did not answer within {deadline.seconds:g}s."
            ) from None
        except httpx.HTTPError as exc:
            log.warning("socrata transport error (%s): %s", ds.key, type(exc).__name__)
            last_error = "The open-data portal could not be reached."
        else:
            if resp.status_code == 200:
                try:
                    rows = resp.json()
                except ValueError:
                    raise ToolError(
                        "upstream_error", "The open-data portal returned invalid JSON."
                    ) from None
                if not isinstance(rows, list):
                    raise ToolError("upstream_error", "Unexpected response from the portal.")
                return [r for r in rows if isinstance(r, dict)]
            if resp.status_code == 400:
                # Never log the response body: Socrata echoes the query, which can carry the
                # Resident's address text.
                log.warning("socrata rejected query on %s: %s", ds.key, _error_code(resp))
                raise ToolError("invalid_query", "The open-data portal rejected a query.")
            last_error = f"The open-data portal returned HTTP {resp.status_code}."
            if resp.status_code not in _RETRY_STATUS:
                break
        if attempt + 1 < MAX_ATTEMPTS:
            time.sleep(min(BACKOFF_SECONDS * (2**attempt), max(0.0, deadline.remaining() - 0.1)))
    raise ToolError("upstream_error", last_error)


def _error_code(resp: httpx.Response) -> str:
    try:
        body = resp.json()
    except ValueError:
        return "invalid-json"
    code = (body.get("errorCode") or body.get("code")) if isinstance(body, dict) else None
    return str(code or "unknown")[:80]


def parallel(
    tasks: Mapping[str, Callable[[], Any]], deadline: Deadline
) -> dict[str, Any | BaseException]:
    """Run independent calls concurrently; a failed/late task maps to its exception."""
    futures = {name: _pool.submit(fn) for name, fn in tasks.items()}
    wait_futures(list(futures.values()), timeout=max(0.0, deadline.remaining()))
    out: dict[str, Any | BaseException] = {}
    for name, fut in futures.items():
        if not fut.done():
            fut.cancel()
            out[name] = ToolError("timeout", "The open-data portal answered too slowly.")
            continue
        exc = fut.exception()
        out[name] = exc if exc is not None else fut.result()
    return out


# --------------------------------------------------------------------------- cache

_CACHE_MAX = 512
_cache: OrderedDict[tuple, tuple[float, Any]] = OrderedDict()
_cache_lock = threading.Lock()


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()


def _freeze(value: Any) -> Any:
    if isinstance(value, list | tuple):
        return tuple(_freeze(v) for v in value)
    if isinstance(value, dict):
        return tuple(sorted((k, _freeze(v)) for k, v in value.items()))
    return value


def _scope() -> tuple[str, str, str]:
    """Cache scope: DATA_MODE + both portal domains, so a mode switch or a portal override
    (tests, staging mirrors) never serves results cached under another configuration."""
    from zeus_data.modes import current_mode

    s = socrata_settings()
    return (current_mode().value, s.chicago_socrata_domain, s.cook_county_socrata_domain)


def ttl_cached[**P, R](fn: Callable[P, R]) -> Callable[P, R]:
    """In-process TTL cache keyed by function + mode + portal domains + args
    (``timeout_seconds`` excluded).

    TTL = ``DATA_LIVE_CACHE_SECONDS`` (default 600; 0 disables). Errors and partial
    (``degraded``) results are never cached.
    Cached pydantic results are deep-copied out so callers cannot mutate the cache.
    """
    name = f"{fn.__module__}.{fn.__qualname__}"

    @functools.wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        ttl = mode_settings().data_live_cache_seconds
        key_kwargs = {k: v for k, v in kwargs.items() if k != "timeout_seconds"}
        key = (name, *_scope(), _freeze(list(args)), _freeze(key_kwargs))
        if ttl > 0:
            with _cache_lock:
                hit = _cache.get(key)
                if hit is not None and hit[0] > time.monotonic():
                    _cache.move_to_end(key)
                    return _copy(hit[1])
        result = fn(*args, **kwargs)
        if ttl > 0 and not _is_error(result) and not getattr(result, "degraded", False):
            with _cache_lock:
                _cache[key] = (time.monotonic() + ttl, _copy(result))
                while len(_cache) > _CACHE_MAX:
                    _cache.popitem(last=False)
        return result

    return wrapper


def _copy(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_copy(deep=True)
    return value


def _is_error(value: Any) -> bool:
    return getattr(value, "error", None) is not None and isinstance(value, BaseModel)


def _dataset(key: str) -> Dataset:
    from zeus_data import registry

    if key in registry.DATASETS:
        return registry.DATASETS[key]
    return next(d for d in registry.COMPUTED_REGIONS.values() if d.key == key)


@ttl_cached
def cached_query(
    dataset_key: str, params: tuple[tuple[str, str | int], ...], *, timeout_seconds: float
) -> list[dict[str, Any]]:
    """``query`` behind the TTL cache, for results shared across calls (citywide figures,
    boundary lookups). ``params`` is a tuple of pairs so that it can be part of the key."""
    return query(_dataset(dataset_key), dict(params), Deadline(timeout_seconds))
