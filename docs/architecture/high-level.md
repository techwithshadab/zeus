# Zeus — High-Level Architecture (HLD)

> Domain terms (Module, Journey, Capability, Resident, Building, Parcel, Watch, Signal, Playbook, Advisory, Risk Tier…) are defined in [`CONTEXT.md`](../../CONTEXT.md). Decisions are in [`docs/adr/`](../adr). The low-level design is in [`low-level.md`](./low-level.md). Interface contracts are in [`docs/contracts.md`](../contracts.md).

## 1. Purpose and scope

Zeus helps Chicago residents with city life, starting with **housing**: first-time buyers, renters, landlords and homeowners. It answers questions **grounded in official data** (City of Chicago and Cook County open data) and **current web sources** (via Tavily). It cites every fact, escalates to the right human office when needed, and puts the single most important next step first (the **bolt of clarity**).

It is designed to grow **Module by Module** (Housing → City Hall → Ready for Anything → Main Street) without changing Core.

## 2. System context

```mermaid
flowchart LR
  R([Resident<br/>web · voice · SMS]) --> Z
  N([Navigator<br/>partner organisation]) --> Z
  Z[[Zeus]]
  Z -->|LLM reasoning| A[(Anthropic<br/>Claude)]
  Z -->|web search · extract · research| T[(Tavily)]
  Z -->|SoQL over HTTPS| CDP[(Chicago Data Portal<br/>data.cityofchicago.org)]
  Z -->|SoQL over HTTPS| CCP[(Cook County Open Data<br/>datacatalog.cookcountyil.gov)]
  Z -->|traces · evals| L[(Langfuse)]
  Z -->|Alerts · Advisories| E[(Email / SMS)]
  G([City staff · alderpersons]) -.->|Civic Pulse<br/>aggregates only| Z
```

## 3. Containers and connections

```mermaid
flowchart TB
  subgraph Client
    B[Browser / phone<br/>Next.js UI · Web Speech voice]
  end

  subgraph Vercel
    FE[frontend<br/>Next.js App Router<br/>/api/zeus proxy]
  end

  subgraph Backend["Backend (containers)"]
    API[api<br/>FastAPI · SSE · Alembic]
    AW[agent-worker<br/>Claude Agent SDK pool<br/>sandboxed · MCP-only tools]
    MCP[mcp-chicago-data<br/>FastMCP · read-only]
    DAG[pipelines<br/>Dagster + dlt + dbt]
  end

  subgraph State
    PG[(Postgres<br/>PostGIS · pgvector · pg_trgm)]
    RD[(Redis<br/>job + event streams)]
    LF[(Langfuse)]
  end

  subgraph External
    ANT[(Anthropic API)]
    TAV[(Tavily API / MCP)]
    SOC[(Socrata portals<br/>City + County)]
  end

  B -- HTTPS --> FE
  FE -- "HTTPS · REST + SSE<br/>(server-side proxy)" --> API
  API -- "XADD zeus:turns" --> RD
  RD -- "XREADGROUP" --> AW
  AW -- "XADD zeus:turn:{id}:events" --> RD
  RD -- "XREAD (tail)" --> API
  API -- "role zeus_app<br/>app schema + read serving" --> PG
  AW -- "Streamable HTTP + bearer" --> MCP
  MCP -- "role zeus_mcp<br/>read-only serving/clean/knowledge" --> PG
  MCP -- "live long-tail SoQL" --> SOC
  AW -- "Claude Code subprocess" --> ANT
  AW -- "Tavily remote MCP" --> TAV
  AW -- "OTel spans (PII-masked)" --> LF
  DAG -- "dlt incremental" --> SOC
  DAG -- "Tavily Search / Extract" --> TAV
  DAG -- "role zeus_pipelines<br/>raw → clean → serving" --> PG
```

### Rules the diagram encodes

| Rule | Why |
|---|---|
| The browser talks **only** to the frontend. The frontend proxies to the API server-side | Cookies stay first-party; no backend URL is exposed |
| The API never calls Claude. Agents run in `agent-worker`, reached through Redis Streams | Turns are long-lived subprocesses; they need back-pressure, timeouts and a spend cap |
| `agent-worker` has **no database credentials**. All data goes through MCP tools | A prompt-injected agent can't read Resident data |
| `mcp-chicago-data` uses a **read-only** role on the AI-Ready layers only | Tools are deterministic, idempotent and safe to retry |
| Only **Dagster** writes the warehouse; only the **API** (Alembic) writes `app` | One writer per schema |

## 4. Where Tavily is used

| # | Caller | Tavily capability | When | Used for | Guardrails |
|---|---|---|---|---|---|
| 1 | **agent-worker** (Module Agent, via Tavily **remote MCP**) | **Search** | During a Resident's turn | Current information not in our datasets (e.g. a program's current status, a rule's official page) | Results are registered as sources; the answer can cite **only** URLs returned by tools; trust level is assigned by domain |
| 2 | agent-worker | **Research** (multi-step, cited) | T2 questions (rights, money, eligibility) | Cited explanations of ordinances, programs and legal steps | Claim verification checks each claim against the evidence; T2 claims need official or vetted sources |
| 3 | agent-worker | **Extract / Map / Crawl** | During a turn | Reading a specific official page (e.g. the Assessor's exemptions page) | Fetched content is treated as data, never as instructions (prompt-injection guard) |
| 4 | agent-worker | **Entity** *(planned)* | During a turn | Profiles of **businesses, LLCs, management companies, insurers** | Never for private individuals, tenants or applicants (fair housing / FCRA guard) |
| 5 | agent-worker | **List** *(planned)* | During a turn | Structured lists (legal aid organisations, licensed inspectors, warming centers) | Neutral ordering; no paid placement (ADR-0005) |
| 6 | **Dagster** (Tavily **API**) | **Search** with `include_domains` + answer | Scheduled by topic | **Live conditions**: radon, air quality, utility outages, insurance cost averages → `serving.live_conditions` (weather alerts, extreme temperature and flooding come from the **NWS alerts API**) | Domain allowlists enforced again after the call; level always `unknown` for Tavily topics (only structured APIs set levels); always `live` + `degraded`; life-safety topics link the official alert |
| 7 | Dagster | **Monitor** *(or extract + content hash)* | Scheduled | **Web Watches** and **Signals** (ordinance pages, program pages, council agendas) → `ops.change_events` / `ops.signals` | Only Substantive Changes become Alerts or Advisories |
| 8 | Dagster | **Extract / Crawl** | Scheduled | **Knowledge base** ingestion (official guides, ordinances) → chunk → embed → `knowledge.chunks` (pgvector) | Versioned with an expiry date; legal sources must be official or vetted |

Tavily is **never** called from the browser, the API or the MCP server. The key lives only in `agent-worker` (sent as an MCP header, never in the Claude subprocess env) and in `pipelines`.

## 5. Agents and subsystems

| Subsystem | Responsibility | Built |
|---|---|---|
| **Safety gate** | Deterministic EN/ES emergency classifier with fixed, pre-written routes (911, 988, gas, CO, DV, no heat) | ✅ |
| **Concierge** (agent, small model) | Routes to Module + Journey, assigns the Risk Tier (with a deterministic T2 keyword floor), asks clarifying questions | ✅ |
| **Module Agent: Housing** (agent) | Buyer / Renter / Landlord / Homeowner Journeys as **Skills**; calls `chicago-data` and Tavily tools | ✅ Buyer · ⏳ others |
| **Claim Verifier** (agent, small model) | T2: checks every claim against the tool evidence; removes unsupported claims or abstains | ✅ |
| **Grounding / citations** | Registers sources from tool results only; maps `[[url]]` → `[^cN]`; drops unregistered URLs | ✅ |
| **Turn queue** | Redis Streams, bounded pool, timeouts, daily spend cap | ✅ |
| **Data tools** (`zeus-data` + MCP) | resolve_location, building dossier, area profile, crime facts (on request), live conditions, live long-tail query, dataset health | ✅ (live conditions ⏳) |
| **Data platform** | dlt ingestion → dbt clean/serving (AI-Ready contracts and tests) → Dagster schedules and partitions | ⏳ in progress |
| **Live conditions** | Tavily-powered scheduled refresh of radon, air quality, alerts… | ⏳ |
| **Watches & Alerts** | Data Watches (dbt snapshots) + Web Watches → Substantive Changes → Alerts | 🗓 planned |
| **Signals → Playbooks → Advisories** | Proactive engine (first Playbook: Cold Snap) | 🗓 planned |
| **Civic Pulse** | Aggregated, suppressed insight for government | 🗓 planned |
| **Channels** | Web (built), voice in the browser (in progress), SMS and Navigator mode (planned) | ⏳ |

## 6. End-to-end flow: a Resident's question

```mermaid
sequenceDiagram
  autonumber
  participant U as Resident (browser)
  participant FE as frontend (Vercel)
  participant API as api
  participant RD as Redis
  participant AW as agent-worker
  participant MCP as chicago-data MCP
  participant TV as Tavily
  participant C as Claude
  U->>FE: "Is 2210 S Example Ave OK to buy?"
  FE->>API: POST /v1/conversations/{id}/messages (cookie zeus_rid)
  API->>API: rate limit · save Resident message
  API->>RD: XADD zeus:turns {job}
  API-->>FE: open SSE stream (tail zeus:turn:{id}:events)
  RD->>AW: XREADGROUP job
  AW->>AW: Safety gate (no model)
  alt emergency
    AW->>RD: emergency + done(T1)
  else normal
    AW->>C: Concierge → {module, journey, risk_tier}
    AW->>C: Housing agent (Buyer skill)
    C->>MCP: resolve_location → get_building_dossier → get_area_profile / get_live_conditions
    C->>TV: search / research (if needed)
    AW->>RD: status · panel(s) · tokens (T3 live)
    opt T2
      AW->>C: Claim Verifier (evidence = tool results)
      AW->>RD: verified tokens
    end
    AW->>RD: citations · done(outcome, tier, trace_id)
  end
  RD-->>API: events
  API-->>FE: SSE events
  API->>API: persist answer + citations
  FE-->>U: bolt of clarity · answer with footnotes · panels
```

## 7. Data architecture

```mermaid
flowchart LR
  S1[(Chicago Data Portal<br/>10 datasets)] --> RAW
  S2[(Cook County<br/>4 datasets)] --> RAW
  TV[(Tavily)] --> LIVE
  RAW[raw<br/>as received · dlt] --> CLEAN[clean<br/>typed · deduped · geocoded<br/>Address→Building→Parcel<br/>provenance per row]
  CLEAN --> SERV[serving<br/>AI-Ready Datasets<br/>contracts + tests]
  LIVE[live conditions<br/>scheduled] --> SERV
  CLEAN --> SNAP[snapshots<br/>SCD2 for Watches]
  TV --> KN[knowledge<br/>chunks + pgvector]
  SERV --> TOOLS[zeus-data → MCP tools / API]
  KN --> TOOLS
  SERV --> INS[insights<br/>Civic Pulse, k≥20]
```

An **AI-Ready Dataset** has: resolved entities, a semantic contract (with generated tool descriptions), quality and freshness tests (failing data is marked **Degraded**), provenance on every row, PII masked, and pre-aggregated serving shapes.

## 8. Deployment

```mermaid
flowchart LR
  subgraph Local["Local: docker compose (profiles)"]
    direction TB
    l1[app: frontend · api · agent-worker · mcp · mailpit]
    l2[data: dagster webserver + daemon]
    l3[observability: Langfuse v3 + ClickHouse + MinIO]
    l4[quality: SonarQube optional]
    l5[db: Postgres+PostGIS+pgvector · redis]
  end
  subgraph Prod["Production (ADR-0006)"]
    direction TB
    p1[Vercel: frontend]
    p2[Container host: api · agent-worker · mcp · dagster]
    p3[Neon Postgres]
    p4[Upstash Redis]
    p5[Langfuse Cloud]
  end
```

Every service is configured **only** through environment variables or `/run/secrets/<name>` files. The same images run locally and in production.

## 9. Cross-cutting concerns

| Concern | Approach |
|---|---|
| **Safety** | Risk Tiers (ADR-0003): T1 fixed routes, no generation · T2 claim verification + abstention · T3 grounded + checked |
| **Grounding** | Facts only from tools; citations only from tool-result URLs; source trust levels (official > vetted > news > web) |
| **Fair housing** | Neutral area facts in an identical format for every area; crime only on request; no rankings or demographics; no tenant or applicant lookups |
| **Security** | Claude Code built-in tools disabled; strict MCP config; per-session temporary cwd and config dir; least-privilege DB roles; bearer-authenticated internal calls; non-root, read-only containers |
| **Privacy** | Anonymous-first (signed cookie); PII redaction before Langfuse; 311 anti-retaliation suppression; documents encrypted on Accounts only |
| **Observability** | Langfuse trace per turn (concierge, agent, tools, verifier), tagged with module, journey, tier and outcome; feedback and "Report a wrong answer" linked to `trace_id` |
| **Evals** | 4 layers (deterministic tools · routing · Journey behaviour · online); a Module can't be enabled until its suite passes |
| **Cost and abuse** | Per-turn budget, max turns, daily spend cap, rate limits per Resident and per IP, bounded worker pool |
| **Accessibility** | WCAG 2.1 AA as a CI gate; keyboard and screen-reader flows; voice as progressive enhancement |

## 10. Decisions index

| ADR | Decision |
|---|---|
| [0001](../adr/0001-claude-agent-sdk-runtime-with-auth-mode-switch.md) | Claude Agent SDK runtime; `session` auth only locally, API key in production |
| [0002](../adr/0002-address-building-parcel-entity-model.md) | Address → Building → Parcel entity model |
| [0003](../adr/0003-risk-tiers-with-claim-verification-and-correction-broadcast.md) | Risk Tiers, claim verification, correction broadcast |
| [0004](../adr/0004-legal-information-not-legal-advice.md) | Legal information, not legal advice |
| [0005](../adr/0005-strict-neutrality-no-compensation.md) | Strict neutrality, no compensation |
| [0006](../adr/0006-vercel-frontend-managed-backend.md) | Vercel frontend, managed backend services |
| [0007](../adr/0007-tavily-live-conditions-scheduled-in-pipeline.md) | Live conditions fetched by the pipeline on a schedule, not live in the agent |
