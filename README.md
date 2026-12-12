# Zeus

**Home stuff, made clear.**

Zeus is an AI assistant for Chicago residents. It starts with housing: renting, buying, owning and managing a home. Ask about an address or a neighborhood, and Zeus returns a plain-English answer built from **official City of Chicago and Cook County data** and **current web sources**. Every fact is cited, the single most important next step comes first (the *bolt of clarity*), and when a person or office needs to act, Zeus tells you which one and what to bring.

---

## Contents

1. [What Zeus does](#1-what-zeus-does)
2. [Use cases](#2-use-cases)
3. [Architecture](#3-architecture)
4. [Subsystems, agents and data tools](#4-subsystems-agents-and-data-tools)
5. [How Tavily is used](#5-how-tavily-is-used)
6. [End-to-end workflow](#6-end-to-end-workflow)
7. [Data sources](#7-data-sources)
8. [Folder structure](#8-folder-structure)
9. [Getting started](#9-getting-started)
10. [Configuration](#10-configuration)
11. [Development](#11-development)
12. [Deployment](#12-deployment)
13. [Safety and responsible AI](#13-safety-and-responsible-ai)
14. [Roadmap / future work](#14-roadmap--future-work)
15. [Documentation index](#15-documentation-index)

---

## 1. What Zeus does

| You are… | Zeus helps you… |
|---|---|
| **Buying your first home** | See a building's violation and permit history, neighborhood facts, radon and other live conditions, inspection prep, the paperwork timeline, insurance basics and true monthly cost |
| **Renting** | Check a building before you sign, understand your rights, get repairs done (with the right office and a ready-to-send Handoff Packet), find affordable options |
| **A landlord** | Stay compliant, watch your property for new violations, follow lawful processes |
| **A homeowner** | Property tax exemptions, appeals, bills and water help |

Each answer:
- starts with **one clear next step**;
- shows **panels** (Property Dossier, Area Profile, Live Conditions, Checklist, Handoff Packet) next to the conversation;
- cites every fact with a footnote showing **source, trust level and data date**;
- ends with an **Outcome**: *Resolved*, *Escalated* (to a named office with a Handoff Packet) or *Emergency* (fixed 911 / 988 / gas / no-heat routes).

## 2. Use cases

The product is organised as **Modules → Journeys → Capabilities**, plus a shared **Core**. Modules are onboarded one at a time; each one brings its own Journeys, Skills, evals and UI panels. The full catalog of about 45 use cases, each as problem → feature → solution, is in [`docs/use-cases.md`](docs/use-cases.md).

| Module | Journeys | Example Capabilities | Status |
|---|---|---|---|
| **Housing** | First-Time Buyer · Renter · Landlord · Homeowner | Property Dossier, Area Profile, Live Conditions (radon, air quality, alerts), Inspection Prep, Tenant Rights Explainer, Issue Resolution Guide, Exemption Checker | **Building now** (Buyer first) |
| **City Hall Decoded** | Permits · Who to call · Meetings · Local rules · 311 · Tickets & fees | Permit Navigator, Who-To-Call, Meeting Digest, Policy Watch | Next |
| **Ready for Anything** | Storms · Heat & cold · Smoke · Outages · Road closures · Where to get help | Hazard Briefing, Help Near Me, Preparedness Plan, Playbooks | Planned |
| **Main Street** | Opening a business · Market · Customers · Compliance | Business Launch Wizard, Market Snapshot, Funding Finder | Planned |

Cross-cutting **Core** Capabilities: Location Resolution · Citations · Resolve-or-Escalate · Emergency routing · Watches & Alerts · Signals → Playbooks → Advisories · Document intake · Languages · Civic Pulse.

## 3. Architecture

```mermaid
flowchart LR
  U([Resident<br/>web · voice]) --> FE[frontend<br/>Next.js · Vercel]
  FE -->|REST + SSE| API[api<br/>FastAPI]
  API <-->|Redis Streams| AW[agent-worker<br/>Claude Agent SDK]
  AW -->|MCP| MCP[mcp-chicago-data<br/>read-only tools]
  AW -->|MCP| TAV[(Tavily)]
  AW --> CL[(Claude)]
  MCP --> PG[(Postgres<br/>PostGIS · pgvector)]
  API --> PG
  DAG[pipelines<br/>Dagster · dlt · dbt] --> PG
  DAG --> SOC[(Chicago & Cook County<br/>open data)]
  DAG --> TAV
  AW -.->|traces| LF[(Langfuse)]
```

- **High-level design:** [`docs/architecture/high-level.md`](docs/architecture/high-level.md). System context, containers and connections, the Tavily usage map, flows, data architecture, deployment and cross-cutting concerns.
- **Low-level design:** [`docs/architecture/low-level.md`](docs/architecture/low-level.md). Classes and files, the sandbox, turn state machine, Redis protocol, routes, data tools, pipeline, DB roles, configuration matrix, limits and tests.
- **Interface contracts:** [`docs/contracts.md`](docs/contracts.md).
- **Decisions:** [`docs/adr/`](docs/adr) (8 ADRs) and the decision summary in [`docs/architecture.md`](docs/architecture.md).

## 4. Subsystems, agents and data tools

### Subsystems

| Subsystem | Lives in | What it does |
|---|---|---|
| Frontend | `apps/frontend` | Landing and neighborhood reports, walk-through checklist, Chicago rules, chat workspace with panels, voice, mock mode |
| API | `apps/api` | Anonymous Resident cookie, conversations over SSE, read endpoints, feedback and wrong-answer reports, migrations, rate limits |
| Agent runtime | `apps/agent-worker` | Turn queue and orchestration of the agents below, inside a sandbox |
| Data tools | `packages/zeus-data` + `services/mcp-chicago-data` | Deterministic, cited queries over AI-Ready Datasets |
| Data platform | `data/pipelines` | Ingestion (dlt), transforms and tests (dbt), orchestration (Dagster), live conditions (Tavily) |
| Observability | Langfuse | One trace per turn with tools, cost, outcome and tier; feedback linked to traces |

### Agents

| Agent | Model role | Job |
|---|---|---|
| **Safety gate** *(not an LLM)* | — | Detects emergencies in English and Spanish and returns fixed routes before any model runs |
| **Concierge** | small (`CLAUDE_MODEL_CONCIERGE`) | Routes to Module + Journey, sets the Risk Tier, asks a clarifying question if needed |
| **Housing Module Agent** | main (`CLAUDE_MODEL_MODULE_AGENT`) | Runs the Journey Skill (`modules/housing/skills/*.md`); calls data and Tavily tools; writes the cited answer |
| **Claim Verifier** | small (`CLAUDE_MODEL_VERIFIER`) | For T2 answers, checks every claim against tool evidence; removes unsupported claims or abstains |
| **Eval judge** | separate model (`CLAUDE_MODEL_JUDGE`) | Offline answer-quality scoring |

### Data tools (MCP server `chicago-data`, also exposed as API read endpoints)

| Tool | Returns | API endpoint |
|---|---|---|
| `resolve_location` | Address candidates with Building, Parcel, ward and community area | `GET /v1/locations/resolve?q=` |
| `get_building_dossier` | Violations, permits, scofflaw/vacancy flags, House Share status, year built, taxpayer of record, 311 by type (suppressed under 3) | `GET /v1/buildings/{id}/dossier` |
| `get_area_profile` | Neighborhood facts with citywide context (no rankings) | `GET /v1/areas/{n}/profile` |
| `get_area_crime_facts` | Only when asked: per-category counts with a caveat | — |
| `get_live_conditions` | Radon, air quality, weather alerts, flooding, temperature, outages, insurance averages | `GET /v1/areas/{n}/live-conditions` |
| `query_dataset` | Live long-tail Socrata query (allowlisted, always marked unverified) | — |
| `list_dataset_health` | Freshness of every dataset | `GET /v1/datasets/health` |

## 5. How Tavily is used

| Where | Tavily capability | Purpose |
|---|---|---|
| **agent-worker** (Tavily remote MCP) | Search · Research · Extract · Map/Crawl (Entity · List planned) | Current information during a conversation, such as cited explanations of rules and programs, official pages, and lists of organisations |
| **pipelines** (Tavily API, scheduled) | Search with per-topic official-domain allowlists and recency filters | **Live conditions**: utility outages and insurance cost context, as cited summaries. Exact figures come from official structured sources: **radon by ZIP** (IEMA), **AQI** (AirNow / Illinois EPA), **weather alerts, extreme temperature, flooding** (NWS) |
| **pipelines** (scheduled) | Monitor (or Extract + content hash) | **Web Watches** and **Signals** (ordinances, programs, agendas) for Alerts and Playbooks |
| **pipelines** (scheduled) | Extract / Crawl | **Knowledge base**: official guides chunked and embedded into pgvector |

Tavily is never called from the browser, the API or the MCP server. Results only become citations if they came back from a tool call. See [`docs/architecture/high-level.md` §4](docs/architecture/high-level.md#4-where-tavily-is-used) and [ADR-0007](docs/adr/0007-tavily-live-conditions-scheduled-in-pipeline.md).

## 6. End-to-end workflow

1. **Ask.** The Resident types or speaks a question in the browser. The Next.js proxy forwards it to the API with the anonymous `zeus_rid` cookie.
2. **Admit.** The API applies rate limits, saves the message, puts a job on `zeus:turns` (Redis Streams) and opens an SSE stream.
3. **Safety.** The agent-worker runs the deterministic emergency check. On a hit, it streams a fixed route (e.g. *"Leave the building, then call 911"*) and stops. No model is called.
4. **Route.** The Concierge picks the Module and Journey and sets the Risk Tier: T2 for rights, money or eligibility, T3 for general questions. Modules that aren't enabled yet get an official link instead of a guess.
5. **Work.** The Housing agent runs the Journey Skill. It resolves the address, pulls the dossier, area profile and live conditions through MCP tools, and uses Tavily for current web facts. Panels stream to the UI as soon as tool results arrive.
6. **Verify.** T3 answers stream live. T2 answers are held while the Claim Verifier checks every claim against the evidence; unsupported claims are removed, or Zeus says it couldn't verify.
7. **Cite and close.** Footnotes are attached, with source, trust level and as-of date. The Outcome (Resolved / Escalated / Emergency) and a Langfuse `trace_id` are sent.
8. **Persist and learn.** The API saves the answer and citations. Thumbs up/down and "Report a wrong answer" are linked to the trace for evals and corrections.
9. **In the background,** Dagster refreshes live conditions (every 30 minutes or daily, depending on the topic) and insurance figures (monthly) on schedules that start automatically. City and County records are read live from the open-data portals ([ADR-0008](docs/adr/0008-live-data-mode-switch.md)).

## 7. Data sources

| Source | Datasets |
|---|---|
| **Chicago Data Portal** | Building Violations, Building Permits, 311 Service Requests, Crimes (area-level, on request), Wards (2023–), Community Areas, Building Code Scofflaw List, Vacant & Abandoned Buildings, House Share Prohibited Buildings, Affordable Rental Housing |
| **Cook County Open Data** | Assessor Parcel Universe, Parcel Addresses (taxpayer of record), Address Points, Residential Characteristics |
| **Official APIs (scheduled)** | NWS alerts API (weather alerts, extreme temperature, flooding), AirNow (air quality), IEMA radon feature service (per-ZIP aggregates) |
| **Live web via Tavily (scheduled)** | Utilities (outages), NAIC and Illinois DOI (insurance averages and market share), official City and County pages |

**How the portal data is read:** by default (`DATA_MODE=live`), the data tools query the Socrata portals in real time with server-side SoQL aggregates, behind a 10-minute cache. No data load is needed. `DATA_MODE=auto` prefers warehouse tables when they exist and are fresh, and `warehouse` uses them only. The warehouse pipeline (dlt + dbt) is paused on branch `wip/warehouse-pipeline`. See [ADR-0008](docs/adr/0008-live-data-mode-switch.md).

Dataset IDs and fields were verified against the Socrata API (see [`docs/contracts.md` §0](docs/contracts.md)).

## 8. Folder structure

```
zeus/
├── apps/
│   ├── frontend/              Next.js UI (landing, neighborhood reports, checklist, rules, chat, voice), /api/zeus proxy, mocks
│   ├── api/                   FastAPI: routes/ (conversations, data), identity, migrations/ (Alembic)
│   └── agent-worker/          Agent runtime: safety, concierge, orchestrator, grounding, queue, tracing
├── services/
│   └── mcp-chicago-data/      FastMCP server exposing zeus-data as tools (read-only DB role)
├── packages/
│   ├── zeus-core/             Typed settings (env or /run/secrets), logging, check-env
│   └── zeus-data/             Query library + output models shared by MCP and API
├── data/
│   └── pipelines/             Dagster code location, dlt ingestion, dbt_project/ (clean, serving, tests)
├── modules/
│   └── housing/               module.yaml + skills/ (_shared, buyer, renter, landlord, homeowner)
├── playbooks/                 Signal → Playbook → Advisory definitions (planned)
├── evals/                     Eval suites that gate Module releases
├── infra/db/                  Postgres image (PostGIS + pgvector) and bootstrap.sql (roles, schemas)
├── scripts/                   init-env, bootstrap-db (Neon), scan (SonarQube / Snyk)
├── docs/
│   ├── architecture/          high-level.md, low-level.md
│   ├── adr/                   Architecture Decision Records
│   ├── contracts.md           Interfaces between subsystems
│   ├── use-cases.md           Full use-case catalog
│   └── review-2026-12-12.md   Expert review findings and decisions
├── CONTEXT.md                 Domain glossary (ubiquitous language)
├── CONTEXT-MAP.md             Bounded contexts (Resident Assistant, City Operations)
├── docker-compose.yml         Profiles: app, data, observability, quality, dev
├── Makefile                   Developer commands
└── .env.example               Every configuration variable, documented
```

## 9. Getting started

**Prerequisites:** Docker (with about 20 GB free), [uv](https://docs.astral.sh/uv/), Node 20+ with pnpm, and `make`.

```bash
git clone https://github.com/techwithshadab/zeus.git && cd zeus
make env          # creates .env with generated internal secrets (never overwrites an existing .env)
```

Edit `.env` and fill in the external keys:

| Variable | Where to get it |
|---|---|
| `CLAUDE_AUTH_MODE=session` + `CLAUDE_CODE_OAUTH_TOKEN` | Local development: run `claude setup-token` and paste the **full** token on one line |
| or `CLAUDE_AUTH_MODE=api_key` + `ANTHROPIC_API_KEY` | Required outside `ZEUS_ENV=local` |
| `TAVILY_API_KEY` | tavily.com |
| `SOCRATA_APP_TOKEN` | data.cityofchicago.org → Developer settings |

```bash
make check-env    # shows which keys are set (masked) and validates them
make up-all       # starts everything; or: make up-app / up-data / up-obs
```

| Service | URL |
|---|---|
| Web app | http://localhost:3000 |
| API docs | http://localhost:8000/docs |
| Dagster | http://localhost:3001 |
| Langfuse | http://localhost:3030 (`admin@zeus.local`, password `LANGFUSE_INIT_USER_PASSWORD` in `.env`) |
| Mailpit | http://localhost:8025 |
| SonarQube (optional) | http://localhost:9000 |

**Data:** nothing to load. With the default `DATA_MODE=live`, addresses, buildings and neighborhoods are read live from the Chicago and Cook County portals. Setting `SOCRATA_APP_TOKEN` avoids anonymous rate limits. With `make up-data`, the Dagster daemon runs the refreshers on their own schedules: live conditions every 30 minutes (fast topics) or daily (radon, flooding, insurance costs), and insurance averages and providers monthly. To fill them right away, open Dagster → *Assets* → materialize `live_conditions_fast`, `live_conditions_slow`, `insurance_averages` and `insurance_providers`.

**Frontend without the backend:** `cd apps/frontend && pnpm install && pnpm dev`. With no `API_INTERNAL_URL` set, it runs on realistic mock data.

## 10. Configuration

All configuration comes from environment variables, documented in [`.env.example`](.env.example). Any variable can also be provided as a file at `/run/secrets/<lower_case_name>`. Each container receives **only** what it needs; the full matrix is in [LLD §8](docs/architecture/low-level.md#8-configuration-matrix-who-gets-what).

| Group | Key variables |
|---|---|
| Runtime | `ZEUS_ENV` (local / staging / production), `LOG_LEVEL` |
| Claude | `CLAUDE_AUTH_MODE`, `CLAUDE_CODE_OAUTH_TOKEN`, `ANTHROPIC_API_KEY`, `CLAUDE_MODEL_*` (per agent role) |
| External data | `TAVILY_API_KEY`, `TAVILY_MCP_URL`, `SOCRATA_APP_TOKEN`, `DATA_MODE` (live / auto / warehouse), `DATA_LIVE_CACHE_SECONDS` |
| Limits | `DAILY_SPEND_CAP_USD`, `PER_TURN_BUDGET_USD`, `AGENT_MAX_TURNS`, `AGENT_WORKER_POOL_SIZE`, `AGENT_TURN_TIMEOUT_SECONDS`, `TOOL_TIMEOUT_SECONDS` |
| Observability | `LANGFUSE_ENABLED`, `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` |
| Scanning (optional) | `SONARQUBE_ENABLED`, `SONAR_*`, `SNYK_ENABLED`, `SNYK_*` |
| Frontend | `API_INTERNAL_URL`, `NEXT_PUBLIC_MOCK_API` |

`CLAUDE_AUTH_MODE=session` is refused unless `ZEUS_ENV=local` ([ADR-0001](docs/adr/0001-claude-agent-sdk-runtime-with-auth-mode-switch.md)).

## 11. Development

| Task | Command |
|---|---|
| Evals (CI gate) | `make eval` (offline) · `make eval-live EVAL_ARGS="--judge"` (against the running stack) |
| Python tests | `make test` (uv; DB tests use a separate `zeus_test` database) |
| Coverage | `make test-cov` |
| Lint / format | `make lint` · `uv run ruff format .` |
| Frontend | `cd apps/frontend && pnpm typecheck && pnpm test && pnpm test:a11y && pnpm build` |
| Security / quality scans | `make scan` (runs only the scanners switched on: SonarQube, Snyk) |
| Logs / status | `make logs s=agent-worker` · `make ps` |
| Stop | `make down` (keeps data volumes) |

Python dependencies are managed with **uv** (one workspace, `uv.lock`); the frontend uses **pnpm**. CI (`.github/workflows/ci.yml`) runs lint, tests with coverage, the frontend build and the Docker builds. Sonar and Snyk jobs run when the repo variables `SONARQUBE_ENABLED` / `SNYK_ENABLED` are `true`.

## 12. Deployment

| Component | Target |
|---|---|
| Frontend | **Vercel** (set `API_INTERNAL_URL` to the public API URL) |
| api, agent-worker, mcp-chicago-data, Dagster | The same Docker images on a managed container host (Railway, Render or Fly.io) |
| Postgres | **Neon** (PostGIS, pgvector, pg_trgm): run `scripts/bootstrap-db.sh`, then `zeus-api-migrate` |
| Redis | **Upstash** |
| Traces | **Langfuse Cloud** |

Production requires `ZEUS_ENV=production` and `CLAUDE_AUTH_MODE=api_key`. See [ADR-0006](docs/adr/0006-vercel-frontend-managed-backend.md).

## 13. Safety and responsible AI

- **Risk Tiers** ([ADR-0003](docs/adr/0003-risk-tiers-with-claim-verification-and-correction-broadcast.md)):
  - **T1 life-safety**: fixed, human-reviewed routes; never generated or machine-translated.
  - **T2 rights, money, eligibility**: official or vetted sources only; every claim verified; abstains when it can't verify.
  - **T3 general**: grounded and cited.
- **Grounding:** facts come only from tools. Citations come only from URLs that tools returned; anything else is dropped.
- **Legal information, not legal advice** ([ADR-0004](docs/adr/0004-legal-information-not-legal-advice.md)) and **no paid placement** ([ADR-0005](docs/adr/0005-strict-neutrality-no-compensation.md)).
- **Fair housing:** neutral, identically formatted area facts; crime data only on request; no rankings or demographics; no lookups of tenants or applicants.
- **Privacy:**
  - Anonymous by default, with personal data redacted before tracing.
  - 311 data is aggregated so tenants who report problems can't be identified.
  - Documents are encrypted and stored only for Residents with an Account.
- **Accountability:**
  - Every answer has a trace, thumbs up/down and "Report a wrong answer".
  - Corrections are broadcast to everyone who received a wrong claim.
  - Modules can't be enabled until their eval suite passes.

## 14. Roadmap / future work

**Near term** (in progress, or next in the build order):
- Live conditions: per-ZIP air quality, once monitor coverage allows (the refreshers already run as scheduled Dagster assets).
- Warehouse pipeline (dlt + dbt, branch `wip/warehouse-pipeline`): finish entity resolution and quality gates, then move `DATA_MODE` from `live` to `auto` to `warehouse` ([ADR-0008](docs/adr/0008-live-data-mode-switch.md)).
- Renter, Landlord and Homeowner Journey Skills with their eval suites; an eval gate in CI and Langfuse datasets.
- The redesigned web experience: neighborhood home reports, walk-through checklist, Chicago rules, voice chat.
- The proactive engine (Signals → Playbooks → Advisories), starting with the **Cold Snap** Playbook: heat-ordinance rights, frozen pipes, utility shutoff protection, warming centers.
- Watches & Alerts: dbt snapshots, Substantive Change rules, email digests.

**Next modules:**
- **City Hall Decoded**, ordered by real 311 volume: everyday services, tickets, fees and bills, the Permit Navigator, Who-To-Call, the Meeting Digest (Clerk eLMS) and Policy Watch.
- **Ready for Anything**: flood, heat, smoke and large-gathering Playbooks; Help Near Me.
- **Main Street**: business launch (State + City steps), market snapshot, funding finder.

**Platform:**
- SMS channel (Twilio) and **Navigator mode** for libraries and community organisations.
- Accounts, saved Properties, encrypted Document intake (leases, insurance quotes).
- **Civic Pulse**: an aggregated, suppressed insight dashboard and open dataset for City departments and alderpersons.
- Eval-gated languages beyond English and Spanish; human-reviewed T1 strings in every Language Access Ordinance language.
- The **City Operations** context: a staff console that receives Handoff Packets as tickets.
- Production hardening: Neon/Upstash migration, network egress policies, KMS envelope encryption, backups and restore drills, SLOs.

## 15. Documentation index

| Document | Contents |
|---|---|
| [`CONTEXT.md`](CONTEXT.md) | Domain glossary: every term used in code and UI |
| [`CONTEXT-MAP.md`](CONTEXT-MAP.md) | Bounded contexts and how they relate |
| [`docs/architecture/high-level.md`](docs/architecture/high-level.md) | High-level architecture |
| [`docs/architecture/low-level.md`](docs/architecture/low-level.md) | Low-level design |
| [`docs/architecture.md`](docs/architecture.md) | Decision summary (sections cited throughout the code) |
| [`docs/contracts.md`](docs/contracts.md) | Interfaces: datasets, serving tables, tools, API and events |
| [`docs/use-cases.md`](docs/use-cases.md) | Full use-case catalog |
| [`docs/adr/`](docs/adr) | Architecture Decision Records |
| [`docs/review-2026-12-12.md`](docs/review-2026-12-12.md) | City, technology and policy expert review |
