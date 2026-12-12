#!/usr/bin/env bash
# Runs once, on first initialisation of the local data volume.
# The SQL lives in bootstrap.sql so production (Neon) applies exactly the same thing.
set -euo pipefail
: "${ZEUS_APP_DB_PASSWORD:?missing}"
: "${ZEUS_MCP_DB_PASSWORD:?missing}"
: "${ZEUS_PIPELINES_DB_PASSWORD:?missing}"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v app_pw="$ZEUS_APP_DB_PASSWORD" -v mcp_pw="$ZEUS_MCP_DB_PASSWORD" \
  -v pipe_pw="$ZEUS_PIPELINES_DB_PASSWORD" -v db="$POSTGRES_DB" \
  -f /docker-entrypoint-initdb.d/bootstrap.sql.inc

# Dagster run/event storage: separate database owned by the pipelines role.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -c "CREATE DATABASE dagster OWNER zeus_pipelines;"
echo "zeus: extensions, schemas and roles created"
