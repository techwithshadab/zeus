"""Zeus API — slice 0: configuration, health and readiness."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from dataclasses import dataclass

import redis.asyncio as aioredis
from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from zeus_core import logging as zeus_logging
from zeus_core.settings import (
    DatabaseSettings,
    RedisSettings,
    RuntimeSettings,
    SecuritySettings,
    load,
)

from zeus_api.routes import conversations
from zeus_api.routes import data as data_routes


@dataclass(frozen=True)
class ApiConfig:
    runtime: RuntimeSettings
    db: DatabaseSettings
    redis: RedisSettings
    security: SecuritySettings
    frontend_origin: str

    @classmethod
    def from_env(cls) -> ApiConfig:
        return cls(
            runtime=load(RuntimeSettings),
            db=load(DatabaseSettings),
            redis=load(RedisSettings),
            security=load(SecuritySettings),
            frontend_origin=os.environ.get("FRONTEND_PUBLIC_URL", "http://localhost:3000"),
        )


def create_app(config: ApiConfig | None = None) -> FastAPI:
    cfg = config or ApiConfig.from_env()
    log = zeus_logging.configure("api", cfg.runtime.log_level)

    state: dict[str, object] = {}

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        engine: AsyncEngine = create_async_engine(cfg.db.sqlalchemy_url, pool_pre_ping=True)
        rds = aioredis.from_url(
            cfg.redis.redis_url.get_secret_value(),
            socket_timeout=30,
            socket_connect_timeout=5,
            health_check_interval=30,
        )
        state.update(engine=engine, redis=rds)
        app.state.engine = engine
        app.state.redis = rds
        log.info("api started env=%s", cfg.runtime.zeus_env.value)
        yield
        await rds.aclose()
        await engine.dispose()

    app = FastAPI(
        title="Zeus API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if cfg.runtime.is_production else "/docs",
        redoc_url=None,
    )
    app.state.config = cfg
    app.include_router(conversations.router)

    # Optional shared secret with the frontend proxy (e.g. when the API is exposed through a
    # tunnel): if ZEUS_PROXY_TOKEN is set, /v1/* requires it. Health checks stay open.
    proxy_token = os.environ.get("ZEUS_PROXY_TOKEN", "")
    if proxy_token:
        import hmac as _hmac

        from starlette.middleware.base import BaseHTTPMiddleware
        from starlette.responses import JSONResponse

        class _ProxyTokenMiddleware(BaseHTTPMiddleware):
            async def dispatch(self, request, call_next):  # noqa: ANN001
                if request.url.path.startswith("/v1/"):
                    got = request.headers.get("x-zeus-proxy-token", "").encode()
                    if not _hmac.compare_digest(got, proxy_token.encode()):
                        return JSONResponse(
                            {"error": {"code": "forbidden", "message": "Not allowed."}},
                            status_code=403,
                        )
                return await call_next(request)

        app.add_middleware(_ProxyTokenMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[cfg.frontend_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["*"],
    )

    app.include_router(data_routes.router)

    @app.get("/healthz", tags=["ops"])
    async def healthz() -> dict[str, str]:
        """Liveness: the process is up."""
        return {"status": "ok"}

    @app.get("/readyz", tags=["ops"])
    async def readyz(response: Response) -> dict[str, object]:
        """Readiness: dependencies reachable."""
        checks: dict[str, str] = {}
        try:
            async with state["engine"].connect() as conn:  # type: ignore[union-attr]
                await conn.execute(text("select 1"))
            checks["database"] = "ok"
        except Exception as exc:  # noqa: BLE001
            checks["database"] = f"error: {type(exc).__name__}"
        try:
            await state["redis"].ping()  # type: ignore[union-attr]
            checks["redis"] = "ok"
        except Exception as exc:  # noqa: BLE001
            checks["redis"] = f"error: {type(exc).__name__}"
        ready = all(v == "ok" for v in checks.values())
        response.status_code = 200 if ready else 503
        return {"status": "ready" if ready else "degraded", "checks": checks}

    @app.get("/v1/meta", tags=["meta"])
    async def meta() -> dict[str, object]:
        return {
            "product": "Zeus",
            "official": False,
            "tagline": "Home stuff, made clear.",
            "environment": cfg.runtime.zeus_env.value,
        }

    return app


def run() -> None:
    import uvicorn

    uvicorn.run(
        "zeus_api.main:create_app",
        factory=True,
        host="0.0.0.0",  # noqa: S104 — inside container
        port=int(os.environ.get("PORT", "8000")),
        proxy_headers=True,
    )
