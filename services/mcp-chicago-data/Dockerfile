# syntax=docker/dockerfile:1.7
# ---------- build ----------
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# Workspace manifests first (layer cache for dependencies)
COPY pyproject.toml uv.lock ./
COPY packages/stoop-core/pyproject.toml packages/stoop-core/
COPY apps/api/pyproject.toml apps/api/
COPY apps/agent-worker/pyproject.toml apps/agent-worker/
COPY services/mcp-chicago-data/pyproject.toml services/mcp-chicago-data/
COPY data/pipelines/pyproject.toml data/pipelines/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package stoop-mcp-chicago-data --no-install-workspace
# Source
COPY packages/stoop-core packages/stoop-core
COPY services/mcp-chicago-data services/mcp-chicago-data
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package stoop-mcp-chicago-data --no-editable

# ---------- runtime ----------
FROM python:3.13-slim-bookworm AS runtime
RUN groupadd --system --gid 10001 stoop \
 && useradd --system --uid 10001 --gid stoop --create-home --home-dir /home/stoop stoop
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 HOME=/home/stoop PORT=8100
WORKDIR /app
COPY --from=build --chown=stoop:stoop /app/.venv /app/.venv

USER stoop
EXPOSE 8100
CMD ["stoop-mcp-chicago-data"]
