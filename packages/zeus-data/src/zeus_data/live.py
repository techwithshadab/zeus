"""Live Socrata queries for long-tail questions. Never AI-Ready: always degraded + live."""

from __future__ import annotations

import logging

import httpx
from sqlalchemy.engine import Connection
from zeus_core.settings import SocrataSettings

from zeus_data import registry
from zeus_data._common import ToolError, citation, guarded, load_health
from zeus_data.models import QueryDatasetResult
from zeus_data.registry import Portal

log = logging.getLogger("zeus_data.live")

MAX_LIMIT = 50
MAX_CLAUSE_LEN = 1000
DEFAULT_TIMEOUT_SECONDS = 15.0


def clamp_limit(limit: int | None) -> int:
    if limit is None:
        return MAX_LIMIT
    return max(1, min(MAX_LIMIT, int(limit)))


def _domain(ds: registry.Dataset, socrata: SocrataSettings | None) -> str:
    if socrata is None:
        return ds.portal.value
    if ds.portal is Portal.CHICAGO:
        return socrata.chicago_socrata_domain
    return socrata.cook_county_socrata_domain


def _clause(name: str, value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if len(value) > MAX_CLAUSE_LEN:
        raise ToolError("invalid_input", f"`{name}` is limited to {MAX_CLAUSE_LEN} characters.")
    return value


@guarded
def query_dataset(
    conn: Connection | None,
    dataset_key: str,
    where: str | None = None,
    select: str | None = None,
    limit: int | None = MAX_LIMIT,
    *,
    socrata: SocrataSettings | None = None,
    http: httpx.Client | None = None,
    timeout_seconds: float | None = None,
) -> QueryDatasetResult:
    """Query an allowlisted dataset live on its Socrata portal (SoQL ``where``/``select``).

    ``conn`` is optional and only used to report the dataset's ingestion health.
    """
    if dataset_key not in registry.LIVE_QUERY_ALLOWLIST:
        allowed = ", ".join(sorted(registry.LIVE_QUERY_ALLOWLIST))
        raise ToolError(
            "dataset_not_allowed",
            f"'{dataset_key}' cannot be queried live. Allowed dataset_key values: {allowed}.",
        )
    ds = registry.get(dataset_key)
    applied_limit = clamp_limit(limit)
    params: dict[str, str] = {"$limit": str(applied_limit)}
    if (w := _clause("where", where)) is not None:
        params["$where"] = w
    if (s := _clause("select", select)) is not None:
        params["$select"] = s

    headers = {"Accept": "application/json"}
    token = socrata.socrata_app_token if socrata else None
    if token is not None and token.get_secret_value().strip():
        headers["X-App-Token"] = token.get_secret_value().strip()

    timeout = timeout_seconds or DEFAULT_TIMEOUT_SECONDS
    url = ds.resource_url(_domain(ds, socrata))
    client = http or httpx.Client(timeout=timeout, follow_redirects=False)
    try:
        resp = client.get(url, params=params, headers=headers, timeout=timeout)
    except httpx.TimeoutException:
        msg = f"The open-data portal did not answer within {timeout:g}s."
        raise ToolError("timeout", msg) from None
    except httpx.HTTPError as exc:
        log.warning("socrata transport error: %s", type(exc).__name__)
        raise ToolError("upstream_error", "The open-data portal could not be reached.") from None
    finally:
        if http is None:
            client.close()

    if resp.status_code == 400:
        detail = ""
        try:
            detail = str(resp.json().get("message", ""))[:300]
        except ValueError:
            pass
        raise ToolError("invalid_query", f"The portal rejected the SoQL query. {detail}".strip())
    if resp.status_code >= 400:
        raise ToolError("upstream_error", f"The open-data portal returned HTTP {resp.status_code}.")
    try:
        rows = resp.json()
    except ValueError:
        raise ToolError("upstream_error", "The open-data portal returned invalid JSON.") from None
    if not isinstance(rows, list):
        raise ToolError("upstream_error", "Unexpected response shape from the open-data portal.")
    rows = [r for r in rows if isinstance(r, dict)][:applied_limit]

    health = load_health(conn, [dataset_key]) if conn is not None else []
    return QueryDatasetResult(
        dataset_key=ds.key,
        dataset_id=ds.dataset_id,
        rows=rows,
        row_count=len(rows),
        limit=applied_limit,
        citations=[citation(dataset_key)],
        data_health=health,
    )
