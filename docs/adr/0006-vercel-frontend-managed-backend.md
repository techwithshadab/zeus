# Vercel for the frontend, managed services for everything else

Production runs the **Next.js frontend on Vercel**. The **backend containers** (api, agent-worker, mcp-chicago-data, Dagster webserver and daemon) are the same Docker images we build locally, running on a **managed container host** (Railway, Render or Fly.io; chosen at deploy time). Stateful services are managed: **Neon** Postgres (supports PostGIS, pgvector and pg_trgm), **Upstash** Redis, and **Langfuse Cloud** for traces. Local development keeps the full docker-compose stack.

Vercel alone can't host the system. The agent-worker runs a long-lived Claude Code subprocess per turn, Dagster needs an always-on daemon and scheduler, and Postgres, Redis and Langfuse are stateful. None of these fit serverless functions.

## Considered options

- **GCP/AWS end to end** (Cloud Run/ECS, Cloud SQL/RDS): more setup and operations for the same result at this stage.
- **A single VM running compose:** cheapest, but a single point of failure for a service residents may rely on during emergencies.

## Consequences

- Every service is configured only through environment variables (already true), so moving between hosts is a config change. The `/run/secrets` file convention covers hosts that mount secrets as files.
- The browser talks only to Vercel. Next.js route handlers proxy to the API (`API_INTERNAL_URL`), keeping cookies first-party.
- Self-hosted Langfuse is local-only. In production the same SDK points at Langfuse Cloud through `LANGFUSE_HOST`. Personal-data redaction before tracing (architecture §15.7) is therefore mandatory before launch.
- Neon must have PostGIS, pgvector and pg_trgm enabled, and the roles and schemas from `infra/db/init` must be applied by a migration step, not the Docker init script.
