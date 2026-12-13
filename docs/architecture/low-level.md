# Zeus — Low-Level Design (LLD)

> Companion to [`high-level.md`](./high-level.md). Interfaces are fixed in [`docs/contracts.md`](../contracts.md). File paths are relative to the repo root.

## 1. Code map

| Path | Package / app | Role |
|---|---|---|
| `packages/zeus-core` | `zeus_core` | Typed settings (`settings.py`), logging, `zeus-check-env` |
| `packages/zeus-data` | `zeus_data` | Deterministic query library over `serving` (+ live Socrata), used by MCP and API |
| `services/mcp-chicago-data` | `zeus_mcp_chicago` | FastMCP server exposing `zeus_data` functions as tools |
| `apps/agent-worker` | `zeus_agent_worker` | Agent runtime pool: safety → concierge → module agent → verifier |
| `apps/api` | `zeus_api` | Public API: identity, conversations (SSE), read endpoints, feedback, migrations |
| `apps/frontend` | Next.js | UI, `/api/zeus/*` proxy, mock mode, voice |
| `data/pipelines` | `zeus_pipelines` + `dbt_project` | Dagster code location: dlt ingestion, dbt models, schedules, live conditions |
| `modules/<module>` | — | `module.yaml` manifest + Journey Skills (Markdown system prompts) |
| `infra/db` | — | Postgres image (PostGIS, pgvector) + `bootstrap.sql` (roles, schemas) |

## 2. agent-worker

### 2.1 Components

```mermaid
classDiagram
  class Worker {
    +run_forever()
    -_handle(entry_id, fields)
    -_emit(turn_id, Event)
    -Semaphore pool
  }
  class Orchestrator {
    +run(TurnRequest) AsyncIterator~Event~
    -_route(req) Route
    -_module_spec(route) AgentSpec
    -_verify(answer, evidence)
  }
  class ClaudeAgentSdkRuntime {
    +stream(AgentSpec, prompt)
    +build_options(spec, workdir) ClaudeAgentOptions
    +model_for(role)
    +tavily_endpoint() McpEndpoint
    +chicago_data_endpoint(url, token) McpEndpoint
  }
  class SourceRegistry {
    +register_tool_result(tool, payload)
    +cite(url) id
    +cited() Citation[]
  }
  class StreamFilter {
    +feed(chunk) str
    +flush() str
    +outcome
  }
  class Tracer { +span(name) ; +flush() }
  Worker --> Orchestrator
  Orchestrator --> ClaudeAgentSdkRuntime
  Orchestrator --> SourceRegistry
  Orchestrator --> StreamFilter
  Orchestrator --> Tracer
  Orchestrator ..> safety : classify()
  Orchestrator ..> concierge : from_structured()
```

| File | Key contents |
|---|---|
| `runtime.py` | `AgentSpec(role, system_prompt, mcp, output_schema, stream_partial)`, `McpEndpoint`, `ClaudeAgentSdkRuntime` |
| `safety.py` | `EmergencyKind`, `ROUTES` (EN/ES fixed text, `reviewed` flag), `classify()`, `detect_language()` |
| `concierge.py` | `ROUTE_SCHEMA` (JSON schema), `SYSTEM_PROMPT`, `Route`, `from_structured()`, T2 keyword floor `apply_floor()` |
| `orchestrator.py` | `TurnRequest`, `Orchestrator.run()`, `VERIFY_SCHEMA`, `NOT_ENABLED` fixed escalations |
| `grounding.py` | `trust_level_for(url)`, `SourceRegistry`, `StreamFilter` (`[[url]]` → `[^cN]`, `<<OUTCOME:…>>` capture) |
| `queue.py` | Redis Streams `Worker`, `enqueue()`, key helpers; runs the housekeeping loops |
| `housekeeping.py` | Crashed-worker recovery (`recover_stale_turns`), "Delete my data" jobs (`process_deletion`, Langfuse trace deletion with retries) |
| `tracing.py` | `Tracer` (Langfuse v5, fail-safe), `redact()`, `delete_traces()` |
| `main.py` | App factory, lifespan starts `Worker.run_forever()`, `/healthz` |

### 2.2 Sandbox: options for every Claude Code subprocess

| Option | Value | Effect |
|---|---|---|
| `tools` | `[]` | All built-in tools (Bash, Read, Write, WebFetch…) disabled |
| `allowed_tools` | `mcp__chicago-data__*`, `mcp__tavily__*` (per spec) | Only allow-listed MCP tools |
| `strict_mcp_config` | `True` | Only declared MCP servers load |
| `setting_sources` | `[]` | No user/project settings, memory, hooks or plugins |
| `permission_mode` | `dontAsk` | No interactive prompts; anything not allowed is denied |
| `cwd` | fresh `TemporaryDirectory` | Deleted after the turn |
| `env` | one Claude credential + `CLAUDE_CONFIG_DIR` in the temp dir | No other secrets; no shared session state |
| `max_turns`, `max_budget_usd` | `AGENT_MAX_TURNS`, `PER_TURN_BUDGET_USD` | Hard cost and loop limits |
| `output_format` | JSON schema (concierge, verifier) | Structured output |
| `include_partial_messages` | `True` for module agents | Token streaming |

### 2.3 Turn state machine

```mermaid
stateDiagram-v2
  [*] --> Safety
  Safety --> Emergency: classify() hit
  Emergency --> Done_T1
  Safety --> Routing
  Routing --> Clarify: needs_clarification
  Routing --> NotEnabled: module disabled
  Routing --> ModuleAgent
  Clarify --> Done
  NotEnabled --> Done: escalation panel
  ModuleAgent --> StreamLive: tier T3
  ModuleAgent --> Buffer: tier T2
  Buffer --> Verify
  Verify --> Emit: revised answer
  Verify --> Abstain: verifier failed
  StreamLive --> Citations
  Emit --> Citations
  Abstain --> Citations
  Citations --> Done
  Done_T1 --> [*]
  Done --> [*]
```

- **Panels** are emitted as soon as a matching tool result arrives (`get_building_dossier` → `building_dossier`, `get_area_profile` → `area_profile`, `get_area_crime_facts` → `area_crime_facts`, `get_live_conditions` → `live_conditions`).
- **Outcome**: the agent ends with `<<OUTCOME:resolved|escalated>>`. The filter hides and captures it, defaulting to `resolved`.
- **Failure**: any exception yields `error(internal)` then `done(escalated)`. The Resident never sees a stack trace.
- **Routing context**: the Concierge gets the last 4 turns (JSON, `[{role, text, module?, journey?}]`) plus the current message. After the model, the deterministic layers run in order: follow-up rule → home-conditions override → T2 floor. **Follow-up rule**: a short (≤ 6 words) or elliptical (≤ 12 words, starting "what about / and / also / ¿y …") message with no strong signal for another Module inherits the previous assistant turn's Module and Journey (an explicit journey hint in the message wins; nothing is inherited from `out_of_scope`). When the model returns Housing with `journey: null`, the UI hint and then the deterministic journey hints fill it (e.g. Airbnb / short-term rental / "list my unit" → landlord).
- **Crashed-worker recovery**: on start and every 5 min the worker `XAUTOCLAIM`s turn jobs idle for more than `2 × AGENT_TURN_TIMEOUT_SECONDS`. If the turn's event stream already ends in `done` the job is only acked; otherwise `error(code="interrupted")` + `done(escalated, T3)` are appended and the job is acked. The turn is never re-run (no double spend).

### 2.4 Redis protocol

| Key | Type | Producer → consumer | Retention |
|---|---|---|---|
| `zeus:turns` | Stream, group `agent-workers` | api `XADD` → worker `XREADGROUP`/`XACK` | `MAXLEN ~10000` |
| `zeus:turn:{turn_id}:events` | Stream, field `e` = `{event, data}` JSON | worker `XADD` → api `XREAD` (tail) | `EXPIRE 3600`, `MAXLEN ~2000` |
| `zeus:spend:{YYYYMMDD}` | String (float) | worker `INCRBYFLOAT` | 3 days |
| `zeus:deletions` | Stream, group `agent-workers`, field `job` = `{trace_ids, turn_ids, attempt}` | api `XADD` on `DELETE /v1/me` → worker (Langfuse trace + turn-stream deletion) | `MAXLEN ~10000` |
| `zeus:rid:{rid}:turns` | Set of turn ids | api `SADD` per turn → api reads on `DELETE /v1/me` | `EXPIRE 3600` |
| `zeus:rl:rid:{rid}`, `zeus:rl:ip:{ip}` | Counter | api `INCR` + 60 s `EXPIRE` | 60 s |

Job payload = `TurnRequest` (`turn_id, conversation_id, message_id, text, journey, address_id, history[≤8]`). History entries are `{role, text}`; assistant entries also carry the routed `module`/`journey`, which the API persists on `app.messages` from the `done` event.

## 3. api

| Route | Handler file | Notes |
|---|---|---|
| `GET /healthz`, `/readyz` | `main.py` | Readiness checks DB and Redis |
| `GET /v1/meta` | `main.py` | Product metadata |
| `POST /v1/conversations` | `routes/conversations.py` | Creates the Resident (cookie) and the conversation |
| `POST /v1/conversations/{id}/messages` | 〃 | Rate limit → persist → enqueue → **SSE relay** (`event:`/`data:` frames, 10 s keep-alive, 120 s idle timeout) → persist answer + citations on `done` |
| `POST /v1/messages/{id}/feedback` · `/report` | 〃 | Ownership-checked; up/down rating; wrong-answer reports (`status=open`) |
| `GET /v1/locations/resolve`, `/v1/buildings/{id}/dossier`, `/v1/areas/{n}/profile`, `/v1/datasets/health` | `routes/data.py` | Sync read-only engine in the threadpool → `zeus_data` |

**Identity** (`identity.py`): cookie `zeus_rid = "<uuid>.<hmac-sha256(APP_SECRET_KEY)[:32]>"`, httpOnly, SameSite=Lax, `Secure` in production, 30 days.

**Migrations** (`migrations/`, run by `zeus-api-migrate` before start): `app.residents`, `app.conversations`, `app.messages`, `app.message_citations`, `app.feedback`, `app.wrong_answer_reports`. The version table is in `app`.

## 4. Data tools (`zeus-data` + MCP)

| Function / MCP tool | Reads | Notes |
|---|---|---|
| `resolve_location(query)` | `serving.address_index` | Exact normalised match (every street-name spelling, `zeus_data.street_names`) → trigram (≥ 0.6, house number must match; same canonical address = exact) → `resolved | ambiguous | not_found | outside_chicago`; also accepts "lat, lon" |
| `get_building_dossier(building_id, pin14?)` | `building_dossier`, `parcel_summary` | `taxpayer_of_record` labelled; 311 counts < 3 dropped again |
| `get_area_profile(n)` | `area_profile`, `citywide_summary` | Citywide values are context, never a ranking |
| `get_area_crime_facts(n)` | `area_crime_facts` | **Only when explicitly asked**; caveat + CPD link always included |
| `get_live_conditions(n?, zip?, topics?)` | `live_conditions` | Falls back to citywide; always `live` + `degraded` |
| `query_dataset(key, where, select, limit≤50)` | Socrata (live) | Allowlist (no crimes, no parcel addresses); always `degraded` |
| `list_dataset_health()` | `dataset_health` | Freshness status per dataset |

**Data modes ([ADR-0008](../adr/0008-live-data-mode-switch.md)).** The four entity tools are wrapped by `@data_mode(name)` (`zeus_data.modes`). With `DATA_MODE=live` (default) they call their Socrata twins in `zeus_data.realtime` (pooled httpx client, retries on 429/5xx, overall deadline = `TOOL_TIMEOUT_SECONDS`, independent queries in a thread pool, TTL cache `DATA_LIVE_CACHE_SECONDS`). `auto` probes `to_regclass` + `serving.dataset_health` inside a SAVEPOINT and uses the warehouse only when it is present and fresh. `warehouse` never goes live. The "Reads" column above is the warehouse path.

All functions return `Result | ErrorResult` and never raise. Every result carries `citations[]`, `data_health[]` and `degraded`. A dataset with no health row is treated as degraded. MCP auth: `Authorization: Bearer $INTERNAL_SERVICE_TOKEN` (constant-time compare); `/healthz` is open.

## 5. Data pipeline

| Stage | Tool | Output |
|---|---|---|
| Ingest | **dlt** Socrata source (paging, `X-App-Token`, retries, incremental cursor per dataset, server-side `$where` windows) | `raw.<dataset_key>` |
| Clean | **dbt** models + macros (address normalisation, PostGIS spatial joins to Wards 2023 / Community Areas, building linkage `match_method`/`match_confidence`) | `clean.*`, with `_source_dataset`, `_source_record_id`, `_ingested_at` |
| Serve | **dbt** models with `contract: {enforced: true}`, column docs, tests | `serving.*` (contracts §2) |
| Health | dbt / Python asset | `serving.dataset_health` |
| Live conditions | Dagster assets `live_conditions_fast` (every 30 min: NWS alerts/temperature, AirNow AQI, outages via Tavily) and `live_conditions_slow` (daily: IEMA radon, NWS flooding, insurance costs via Tavily) | `serving.live_conditions` (contracts §5) |
| Insurance | Dagster assets `insurance_averages`, `insurance_providers` (monthly; NAIC via Tavily) | `serving.insurance_averages`, `serving.insurance_providers` (contracts §4a.1, §6) |
| Orchestrate | **Dagster** (`dagster-dlt`, `dagster-dbt`), monthly partitions for 311 and crimes, daily schedule | Lineage, backfills, sensors (Watches/Signals later) |

All refresher schedules have `default_status=RUNNING` (they start with the daemon) and assets carry a `RetryPolicy` (3 retries, exponential from 60 s) plus run metadata (per-item statuses, rows in table). A run fails, so it is retried, only when every item failed. A missing `TAVILY_API_KEY` skips Tavily topics and fails the insurance assets without retrying. **The ingest, clean and serve rows above (dlt + dbt) are paused on branch `wip/warehouse-pipeline`; the entity tools read Socrata live meanwhile (ADR-0008).**

Initial windows (warehouse pipeline): 311 = 13 months, crimes = 5 years, everything else = full history; Cook County = latest assessment year, Chicago only.

## 6. Database

| Schema | Owner (writer) | `zeus_app` (api) | `zeus_mcp` (MCP) | `zeus_pipelines` (Dagster) |
|---|---|---|---|---|
| `app`, `platform` | zeus_app | RW | — | R |
| `ops` | zeus_app | RW | — | R + insert/update |
| `raw` | zeus_pipelines | — | — | RW |
| `clean`, `serving`, `knowledge` | zeus_pipelines | R | R | RW |
| `insights` | zeus_pipelines | R | — | RW |

Extensions: `postgis`, `vector`, `pg_trgm`, `pgcrypto`. Dagster storage uses a separate database `dagster`. The bootstrap SQL is shared by local Docker and production (`scripts/bootstrap-db.sh`).

## 7. Frontend

| Area | Implementation |
|---|---|
| Routing | App Router: `/` (landing: hero, coverage, neighborhoods + home report drawer, checklist, Chicago rules, Ask Zeus), `/journeys/[journey]` (workspace), `/about` |
| Proxy | `app/api/zeus/[...path]/route.ts`: allowlisted §4 routes → `API_INTERNAL_URL`; forwards only `zeus_rid`; strips cookie `Domain`; streams SSE; friendly 502 |
| Streaming | Typed SSE parser (handles chunk splits, CRLF, UTF-8 splits); events → chat state |
| Mock mode | `NEXT_PUBLIC_MOCK_API=true`, or dev with no `API_INTERNAL_URL`; fixtures in `src/mocks` cover the scenarios (ambiguous address, degraded data, emergency, crime facts, escalation, error) |
| Panels | Dossier, Area Profile, Crime Facts (caveat always visible), Live Conditions (risk colours), Checklist, Handoff Packet (copy/print), Next Step (bolt of clarity) |
| Voice | Web Speech API (recognition + synthesis), progressive enhancement, explicit mic-active state |
| Quality | `pnpm typecheck · build · test · test:a11y` (axe-core, WCAG 2.0/2.1 A/AA) |

## 8. Configuration matrix (who gets what)

| Variable group | frontend | api | agent-worker | mcp | pipelines |
|---|---|---|---|---|---|
| `DATABASE_URL` | — | zeus_app | **—** | zeus_mcp | zeus_pipelines |
| `REDIS_URL` | — | ✔ | ✔ | — | — |
| Claude (`CLAUDE_AUTH_MODE`, token/key, models) | — | — | ✔ | — | — |
| `TAVILY_API_KEY` | — | — | ✔ | — | ✔ |
| `SOCRATA_APP_TOKEN` | — | — | — | ✔ | ✔ |
| Langfuse keys | — | — | ✔ | — | — |
| `APP_SECRET_KEY` | — | ✔ | — | ✔ | — |
| `INTERNAL_SERVICE_TOKEN` | — | ✔ | ✔ | ✔ | — |
| `API_INTERNAL_URL`, `NEXT_PUBLIC_MOCK_API` | ✔ | — | — | — | — |
| Limits (`DAILY_SPEND_CAP_USD`, `PER_TURN_BUDGET_USD`, `AGENT_*`) | — | ✔ | ✔ | — | — |

## 9. Limits, timeouts and failure behaviour

| Mechanism | Default | On breach |
|---|---|---|
| Turn timeout | 60 s (`AGENT_TURN_TIMEOUT_SECONDS`) | `error(timeout)` + `done(escalated)` |
| Tool timeout | 15 s (`TOOL_TIMEOUT_SECONDS`) | Tool returns `{error: {code: timeout}}`; agent explains or escalates |
| Max agent turns | 12 | SDK stops the loop |
| Per-turn budget | $0.50 | SDK stops |
| Daily spend cap | $25 | Worker refuses new turns with `error(capacity)` |
| Rate limits | 10 turns/min per Resident, 30 per IP | HTTP 429 |
| Worker pool | 4 concurrent turns | Queue back-pressure |
| SSE idle | 120 s | `error(timeout)` frame |
| Verifier failure (T2) | — | Abstain + escalate (never show unverified T2) |
| Langfuse down | — | Turn continues untraced |
| Data not fresh | — | `degraded: true` → banner and agent disclosure |

## 10. Testing

| Layer | Where | What |
|---|---|---|
| Unit | `packages/*/tests`, `apps/*/tests`, `services/*/tests` | Settings, safety (EN/ES T1 set), grounding, orchestrator (scripted runtime), tracing, data functions against `zeus_test` |
| Contract | API route tests, MCP tool listing, frontend type/fixture tests | Shapes in `docs/contracts.md` |
| Pipeline | `dbt build` tests (not_null, unique, accepted_values, geography, contracts) | AI-Ready gates |
| Frontend | vitest + axe-core | SSE parser, proxy, a11y |
| Evals (planned gate) | `evals/` + Langfuse datasets | Routing, Journey behaviour, grounding, fair-housing pairs, emergency recall |

## 11. Claim verification (T2): as built

- The verifier (default `CLAUDE_MODEL_VERIFIER=claude-sonnet-5-5`) **does not rewrite answers**. It returns `unsupported_sentences`, copied verbatim, and `remove_unsupported()` deletes exactly those from the original draft. Citations and markers stay intact, emptied headings are dropped, and one closing note is added.
- Refusals, capability statements and next steps are protected and never deleted. If the verifier flags more than ~50% of the answer, that is treated as a verifier failure: the answer is kept with a caution note. If the verifier is unavailable, Zeus abstains.
- `soften_legal_conclusions()` deterministically rewrites "illegal / illegally / unlawful / is legal" into "prohibited / against the rules / allowed", keeping "legal aid/advice/help" (ADR-0004). It applies to T3 and T2 output.

## 12. Evals

`make eval` runs the offline suites, which are the CI gate: safety 100%, routing ≥ 95%, grounding 100%, behaviour ≥ 90% over recorded transcripts in `evals/recordings/`. `make eval-live EVAL_ARGS="--judge"` replays the datasets against the running stack, with an LLM judge, Langfuse dataset runs, and `--record` to refresh recordings. Last live run (2026-12-12): behaviour 25/25 with the judge, routing 19/20 (the miss, r-ll-02, was journey `null` instead of `landlord`; fixed by the journey fallback above, not yet re-run live). Routing items may carry `history` (follow-ups: offline it goes to the Concierge layers, live the resident turns are replayed in the same conversation first) and `simulate_journey` (offline: the journey a mistaken model returns).
