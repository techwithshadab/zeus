#!/usr/bin/env bash
# Apply infra/db/bootstrap.sql to ANY Postgres (e.g. Neon in production).
#   DATABASE_ADMIN_URL=postgresql://... ZEUS_APP_DB_PASSWORD=... ZEUS_MCP_DB_PASSWORD=... \
#   ZEUS_PIPELINES_DB_PASSWORD=... scripts/bootstrap-db.sh
# Requires psql. On Neon, postgis / vector / pg_trgm / pgcrypto are supported extensions.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${DATABASE_ADMIN_URL:?set DATABASE_ADMIN_URL (admin connection string)}"
: "${ZEUS_APP_DB_PASSWORD:?}"; : "${ZEUS_MCP_DB_PASSWORD:?}"; : "${ZEUS_PIPELINES_DB_PASSWORD:?}"
db="$(psql "$DATABASE_ADMIN_URL" -Atc 'select current_database()')"
psql "$DATABASE_ADMIN_URL" -v ON_ERROR_STOP=1 \
  -v app_pw="$ZEUS_APP_DB_PASSWORD" -v mcp_pw="$ZEUS_MCP_DB_PASSWORD" \
  -v pipe_pw="$ZEUS_PIPELINES_DB_PASSWORD" -v db="$db" -f infra/db/bootstrap.sql
echo "Bootstrapped $db. Create a separate database for Dagster storage (owner zeus_pipelines)."
