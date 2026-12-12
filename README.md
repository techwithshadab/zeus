# Stoop

**Your neighbor who knows how Chicago works.** Unofficial, independent, free.
Stoop is not affiliated with the City of Chicago.

- Domain glossary: [`CONTEXT.md`](CONTEXT.md) · context map: [`CONTEXT-MAP.md`](CONTEXT-MAP.md)
- Architecture: [`docs/architecture.md`](docs/architecture.md) · use cases: [`docs/use-cases.md`](docs/use-cases.md)
- Decisions: [`docs/adr/`](docs/adr) · expert review: [`docs/review-2026-12-12.md`](docs/review-2026-12-12.md)

## Quick start

```bash
make env          # creates .env with generated internal secrets (never overwrites)
# edit .env → fill in the EXTERNAL KEYS section:
#   CLAUDE_AUTH_MODE=session + CLAUDE_CODE_OAUTH_TOKEN (local dev; `claude setup-token`)
#   or CLAUDE_AUTH_MODE=api_key + ANTHROPIC_API_KEY (required outside local)
#   TAVILY_API_KEY, SOCRATA_APP_TOKEN
make check-env    # masked view of keys + validation
make up-all       # everything; or up-app / up-data / up-obs
```

| Service | URL |
|---|---|
| Frontend | http://localhost:3000 |
| API (docs in local) | http://localhost:8000/docs |
| Dagster | http://localhost:3001 |
| Langfuse | http://localhost:3030 |
| Mailpit | http://localhost:8025 |

## Configuration

Everything is configured through environment variables — documented in
[`.env.example`](.env.example). Any variable may instead be provided as a
mounted secret file at `/run/secrets/<lower_case_name>` (Docker/Kubernetes
secrets). Each container receives only the variables it needs: e.g. the
agent-worker has **no database credentials** and the MCP server has **no
Claude/Tavily keys**.

`CLAUDE_AUTH_MODE=session` is refused unless `STOOP_ENV=local` (ADR-0001).

## Layout

```
apps/frontend           Next.js (TS, Tailwind)
apps/api                FastAPI
apps/agent-worker       Claude Agent SDK runtime (sandboxed: MCP tools only)
services/mcp-chicago-data  FastMCP server over AI-Ready Datasets (read-only DB role)
data/pipelines          Dagster + dlt + dbt
packages/stoop-core     shared typed settings
modules/<module>        module.yaml, skills, prompts
playbooks/              Signal → Playbook → Advisory definitions
evals/                  eval suites (gate Module releases)
infra/db                Postgres 16 + PostGIS + pgvector, roles & schemas
```
