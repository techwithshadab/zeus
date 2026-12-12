#!/usr/bin/env bash
# Runs once, on first initialisation of the data volume.
# Creates extensions, schemas and least-privilege roles (architecture §8, §15.1, §15.6).
# Role passwords come from the environment — never hard-coded.
set -euo pipefail

: "${STOOP_APP_DB_PASSWORD:?missing}"
: "${STOOP_MCP_DB_PASSWORD:?missing}"
: "${STOOP_PIPELINES_DB_PASSWORD:?missing}"

psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v app_pw="$STOOP_APP_DB_PASSWORD" \
  -v mcp_pw="$STOOP_MCP_DB_PASSWORD" \
  -v pipe_pw="$STOOP_PIPELINES_DB_PASSWORD" \
  -v db="$POSTGRES_DB" <<'SQL'
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Roles: one per writer
CREATE ROLE stoop_app       LOGIN PASSWORD :'app_pw';
CREATE ROLE stoop_mcp       LOGIN PASSWORD :'mcp_pw';
CREATE ROLE stoop_pipelines LOGIN PASSWORD :'pipe_pw';

REVOKE ALL ON SCHEMA public FROM PUBLIC;
REVOKE CREATE ON DATABASE :"db" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db" TO stoop_app, stoop_mcp, stoop_pipelines;

-- Schemas and owners: Alembic (stoop_app) owns app/platform/ops;
-- dbt/dlt (stoop_pipelines) own raw/clean/serving/knowledge/insights.
CREATE SCHEMA app       AUTHORIZATION stoop_app;
CREATE SCHEMA platform  AUTHORIZATION stoop_app;
CREATE SCHEMA ops       AUTHORIZATION stoop_app;
CREATE SCHEMA raw       AUTHORIZATION stoop_pipelines;
CREATE SCHEMA clean     AUTHORIZATION stoop_pipelines;
CREATE SCHEMA serving   AUTHORIZATION stoop_pipelines;
CREATE SCHEMA knowledge AUTHORIZATION stoop_pipelines;
CREATE SCHEMA insights  AUTHORIZATION stoop_pipelines;

-- Extensions live in public; everyone needs to use their types/functions.
GRANT USAGE ON SCHEMA public TO stoop_app, stoop_mcp, stoop_pipelines;

-- MCP: read-only on AI-Ready layers only. No access to app (Resident data).
GRANT USAGE ON SCHEMA serving, clean, knowledge TO stoop_mcp;
ALTER DEFAULT PRIVILEGES FOR ROLE stoop_pipelines IN SCHEMA serving, clean, knowledge
  GRANT SELECT ON TABLES TO stoop_mcp;

-- App: reads AI-Ready layers + insights; owns its own schemas.
GRANT USAGE ON SCHEMA serving, clean, knowledge, insights TO stoop_app;
ALTER DEFAULT PRIVILEGES FOR ROLE stoop_pipelines IN SCHEMA serving, clean, knowledge, insights
  GRANT SELECT ON TABLES TO stoop_app;

-- Pipelines: read app/ops for Watches, Civic Pulse aggregates, change events.
GRANT USAGE ON SCHEMA app, ops, platform TO stoop_pipelines;
ALTER DEFAULT PRIVILEGES FOR ROLE stoop_app IN SCHEMA app, ops, platform
  GRANT SELECT ON TABLES TO stoop_pipelines;
-- Pipelines write detected Substantive Changes / Signals into ops.
ALTER DEFAULT PRIVILEGES FOR ROLE stoop_app IN SCHEMA ops
  GRANT INSERT, UPDATE ON TABLES TO stoop_pipelines;

-- Dagster run/event storage: separate database owned by the pipelines role.
CREATE DATABASE dagster OWNER stoop_pipelines;
SQL

echo "stoop: extensions, schemas and roles created"
