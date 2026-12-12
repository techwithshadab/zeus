"""chicago-data MCP server — slice 0: authenticated skeleton + health.

Data tools (resolve_location, get_building_dossier, get_area_profile,
query_dataset) arrive in slice 2. This server connects to Postgres with the
read-only ``stoop_mcp`` role (serving/clean/knowledge only).
"""

from __future__ import annotations

import hmac
import os

from fastmcp import FastMCP
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from stoop_core import logging as stoop_logging
from stoop_core.settings import RuntimeSettings, SecuritySettings, load

mcp = FastMCP(
    name="chicago-data",
    instructions=(
        "Deterministic tools over Chicago AI-Ready Datasets. Every result carries "
        "provenance (dataset id, source record id, ingested_at) for Citations."
    ),
)


@mcp.tool
def server_info() -> dict[str, object]:
    """Describe this server and its data freshness contract."""
    return {"server": "chicago-data", "version": "0.1.0", "tools_ready": ["server_info"]}


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


class BearerTokenMiddleware(BaseHTTPMiddleware):
    """Only internal callers holding INTERNAL_SERVICE_TOKEN may use the MCP endpoint."""

    def __init__(self, app, token: str) -> None:  # noqa: ANN001
        super().__init__(app)
        self._expected = f"Bearer {token}".encode()

    async def dispatch(self, request: Request, call_next):  # noqa: ANN001
        if request.url.path == "/healthz":
            return await call_next(request)
        supplied = request.headers.get("authorization", "").encode()
        if not hmac.compare_digest(supplied, self._expected):
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        return await call_next(request)


def create_app():  # noqa: ANN201
    runtime = load(RuntimeSettings)
    stoop_logging.configure("mcp-chicago-data", runtime.log_level)
    security = load(SecuritySettings)
    app = mcp.http_app(path="/mcp")
    app.add_middleware(
        BearerTokenMiddleware, token=security.internal_service_token.get_secret_value()
    )
    return app


def run() -> None:
    import uvicorn

    uvicorn.run(create_app(), host="0.0.0.0", port=int(os.environ.get("PORT", "8100")))  # noqa: S104
