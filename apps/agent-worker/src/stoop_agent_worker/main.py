"""Agent worker — slice 0: validate config (incl. ADR-0001 auth rule) and serve health.

The job-consumer loop (Redis queue → AgentRuntime → streamed events) lands in slice 3.
"""

from __future__ import annotations

import os
import sys

from fastapi import FastAPI
from stoop_core import logging as stoop_logging
from stoop_core.settings import (
    ClaudeSettings,
    ConfigError,
    LangfuseSettings,
    LimitsSettings,
    RuntimeSettings,
    TavilySettings,
    load,
)

from stoop_agent_worker.runtime import ClaudeAgentSdkRuntime


def create_app() -> FastAPI:
    runtime_cfg = load(RuntimeSettings)
    log = stoop_logging.configure("agent-worker", runtime_cfg.log_level)

    # Fail fast: refuses CLAUDE_AUTH_MODE=session outside STOOP_ENV=local.
    claude = load(ClaudeSettings)
    tavily = load(TavilySettings)
    limits = load(LimitsSettings)
    langfuse = load(LangfuseSettings)
    agent_runtime = ClaudeAgentSdkRuntime(claude, limits, tavily)

    log.info(
        "agent-worker ready env=%s auth_mode=%s tavily=%s langfuse=%s pool=%s",
        runtime_cfg.stoop_env.value,
        claude.claude_auth_mode.value,
        "configured" if agent_runtime.tavily_endpoint() else "missing",
        "on" if langfuse.active else "off",
        limits.agent_worker_pool_size,
    )

    app = FastAPI(title="Stoop agent-worker", docs_url=None, redoc_url=None)

    @app.get("/healthz")
    async def healthz() -> dict[str, object]:
        return {
            "status": "ok",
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
