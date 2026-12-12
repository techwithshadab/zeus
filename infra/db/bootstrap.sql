-- Zeus database bootstrap: extensions, least-privilege roles, schemas.
-- Used by BOTH the local Docker init script and production (Neon) via
-- scripts/bootstrap-db.sh. Run once per database.
-- psql variables required: app_pw, mcp_pw, pipe_pw, db
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Roles: one per writer
CREATE ROLE zeus_app       LOGIN PASSWORD :'app_pw';
CREATE ROLE zeus_mcp       LOGIN PASSWORD :'mcp_pw';
CREATE ROLE zeus_pipelines LOGIN PASSWORD :'pipe_pw';

REVOKE ALL ON SCHEMA public FROM PUBLIC;
REVOKE CREATE ON DATABASE :"db" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db" TO zeus_app, zeus_mcp, zeus_pipelines;

-- Schemas and owners: Alembic (zeus_app) owns app/platform/ops;
-- dbt/dlt (zeus_pipelines) own raw/clean/serving/knowledge/insights.
CREATE SCHEMA app       AUTHORIZATION zeus_app;
CREATE SCHEMA platform  AUTHORIZATION zeus_app;
CREATE SCHEMA ops       AUTHORIZATION zeus_app;
CREATE SCHEMA raw       AUTHORIZATION zeus_pipelines;
CREATE SCHEMA clean     AUTHORIZATION zeus_pipelines;
CREATE SCHEMA serving   AUTHORIZATION zeus_pipelines;
CREATE SCHEMA knowledge AUTHORIZATION zeus_pipelines;
CREATE SCHEMA insights  AUTHORIZATION zeus_pipelines;

-- Extensions live in public; everyone needs to use their types/functions.
GRANT USAGE ON SCHEMA public TO zeus_app, zeus_mcp, zeus_pipelines;

-- MCP: read-only on AI-Ready layers only. No access to app (Resident data).
GRANT USAGE ON SCHEMA serving, clean, knowledge TO zeus_mcp;
ALTER DEFAULT PRIVILEGES FOR ROLE zeus_pipelines IN SCHEMA serving, clean, knowledge
  GRANT SELECT ON TABLES TO zeus_mcp;

-- App: reads AI-Ready layers + insights; owns its own schemas.
GRANT USAGE ON SCHEMA serving, clean, knowledge, insights TO zeus_app;
ALTER DEFAULT PRIVILEGES FOR ROLE zeus_pipelines IN SCHEMA serving, clean, knowledge, insights
  GRANT SELECT ON TABLES TO zeus_app;

-- Pipelines: read app/ops for Watches, Civic Pulse aggregates, change events.
GRANT USAGE ON SCHEMA app, ops, platform TO zeus_pipelines;
ALTER DEFAULT PRIVILEGES FOR ROLE zeus_app IN SCHEMA app, ops, platform
  GRANT SELECT ON TABLES TO zeus_pipelines;
-- Pipelines write detected Substantive Changes / Signals into ops.
ALTER DEFAULT PRIVILEGES FOR ROLE zeus_app IN SCHEMA ops
  GRANT INSERT, UPDATE ON TABLES TO zeus_pipelines;
