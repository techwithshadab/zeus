"""Agent worker: validate config (incl. ADR-0001 auth rule), run the turn queue, serve health."""

from __future__ import annotations

import asyncio
import contextlib
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import redis.asyncio as aioredis
from fastapi import FastAPI
from zeus_core import logging as zeus_logging
from zeus_core.settings import (
    ClaudeSettings,
    ConfigError,
    LangfuseSettings,
    LimitsSettings,
    RedisSettings,
    RuntimeSettings,
    TavilySettings,
    load,
)

from zeus_agent_worker.orchestrator import Orchestrator
from zeus_agent_worker.queue import Worker
from zeus_agent_worker.runtime import ClaudeAgentSdkRuntime
from zeus_agent_worker.tracing import Tracer


def _modules_dir() -> Path:
    env = os.environ.get("ZEUS_MODULES_DIR")
    if env:
        return Path(env)
    for candidate in (Path("/app/modules"), Path(__file__).resolve().parents[4] / "modules"):
        if candidate.is_dir():
            return candidate
    raise ConfigError("Module skills not found; set ZEUS_MODULES_DIR.")


def create_app() -> FastAPI:
    runtime_cfg = load(RuntimeSettings)
    log = zeus_logging.configure("agent-worker", runtime_cfg.log_level)

    # Fail fast: refuses CLAUDE_AUTH_MODE=session outside ZEUS_ENV=local.
    claude = load(ClaudeSettings)
    tavily = load(TavilySettings)
    limits = load(LimitsSettings)
    langfuse = load(LangfuseSettings)
    redis_cfg = load(RedisSettings)
    internal_token = os.environ.get("INTERNAL_SERVICE_TOKEN", "")
    mcp_url = os.environ.get("MCP_CHICAGO_DATA_URL", "http://mcp-chicago-data:8100/mcp")

    agent_runtime = ClaudeAgentSdkRuntime(claude, limits, tavily)
    tracer = Tracer(langfuse)
    orch = Orchestrator(
        agent_runtime,
        tracer,
        _modules_dir(),
        agent_runtime.chicago_data_endpoint(mcp_url, internal_token) if internal_token else None,
    )
    state: dict = {}

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        r = aioredis.from_url(
            redis_cfg.redis_url.get_secret_value(),
            socket_timeout=30,
            socket_connect_timeout=5,
            health_check_interval=30,
        )
        worker = Worker(
            r, orch, limits, delete_traces=tracer.delete_traces if tracer.active else None
        )
        task = asyncio.create_task(worker.run_forever())
        state.update(redis=r, worker=worker, task=task)
        log.info(
            "agent-worker ready env=%s auth_mode=%s tavily=%s langfuse=%s pool=%s",
            runtime_cfg.zeus_env.value,
            claude.claude_auth_mode.value,
            "configured" if agent_runtime.tavily_endpoint() else "missing",
            "on" if langfuse.active else "off",
            limits.agent_worker_pool_size,
        )
        yield
        worker.stop()
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        tracer.flush()
        await r.aclose()

    app = FastAPI(title="Zeus agent-worker", docs_url=None, redoc_url=None, lifespan=lifespan)

    @app.get("/healthz")
    async def healthz() -> dict[str, object]:
        task = state.get("task")
        return {
            "status": "ok" if task and not task.done() else "degraded",
            "auth_mode": claude.claude_auth_mode.value,
            "tavily": agent_runtime.tavily_endpoint() is not None,
            "langfuse": langfuse.active,
        }

    return app


def run() -> None:
    import uvicorn

    try:
        app = create_app()
    except ConfigError as exc:
        print(f"[agent-worker] configuration error: {exc}", file=sys.stderr)
        sys.exit(2)
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8200")))  # noqa: S104
