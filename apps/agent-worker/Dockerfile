# syntax=docker/dockerfile:1.7
# ---------- build ----------
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# Workspace manifests first (layer cache for dependencies)
COPY pyproject.toml uv.lock ./
COPY packages/zeus-core/pyproject.toml packages/zeus-core/
COPY packages/zeus-data/pyproject.toml packages/zeus-data/
COPY apps/api/pyproject.toml apps/api/
COPY apps/agent-worker/pyproject.toml apps/agent-worker/
COPY services/mcp-chicago-data/pyproject.toml services/mcp-chicago-data/
COPY data/pipelines/pyproject.toml data/pipelines/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package zeus-agent-worker --no-install-workspace
# Source
COPY packages/zeus-core packages/zeus-core
COPY apps/agent-worker apps/agent-worker
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package zeus-agent-worker --no-editable

# ---------- runtime ----------
FROM python:3.13-slim-bookworm AS runtime
RUN groupadd --system --gid 10001 zeus \
 && useradd --system --uid 10001 --gid zeus --create-home --home-dir /home/zeus zeus
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 HOME=/home/zeus PORT=8200
WORKDIR /app
COPY --from=build --chown=zeus:zeus /app/.venv /app/.venv

COPY --chown=zeus:zeus modules /app/modules
ENV ZEUS_MODULES_DIR=/app/modules
USER zeus
EXPOSE 8200
CMD ["zeus-agent-worker"]
