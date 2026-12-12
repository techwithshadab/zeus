# Architecture & Flow — Zeus (decision summary)

> **Status:** Agreed in the grilling session on 2026-12-12. Domain terms are defined in [`/CONTEXT.md`](../CONTEXT.md), use cases in [`use-cases.md`](./use-cases.md), and decisions in [`adr/`](./adr/).

## 1. Scope

- A production-grade design, built today as thin vertical slices.
- **Housing** (Buyer, Renter, Landlord) is built in depth first. City Hall Decoded, Main Street and Ready for Anything are each onboarded later, in depth, one at a time.

## 2. Domain structure

- **Module → Journey → Capability**, plus a shared **Core**. Modules never import from each other. Moving between Modules happens only through a **Handoff** via the Concierge.
- A Capability used by more than one Module is promoted to Core.
- Each Module is a folder with a `module.yaml` manifest: Journeys, Skills, tools, subagents, required AI-Ready Datasets, eval suite, UI panels. The platform discovers Modules by reading these manifests.

## 3. Residents & identity

- Residents start anonymous (a signed cookie that lasts 30 days). An Account (email magic link or Google OAuth) is optional and is required for Watches, saved Properties and stored Documents.
- Documents: anonymous uploads last only for the session; on an Account they are encrypted, the Resident can delete them, and they expire after 90 days.
- A Conversation belongs to the Resident and is independent of Journeys. Progress is kept in a Journey Run.

## 4. Agent runtime (ADR-0001)

- Claude Agent SDK (Python) behind an `AgentRuntime` interface.
- `CLAUDE_AUTH_MODE=session|api_key`. `session` (a Claude Code OAuth token) is for local development only. The app refuses to start in `session` mode when `ENV=production`.

## 5. Agent topology

```
Resident ─▶ Emergency/safety classifier (deterministic, runs first)
         ─▶ Concierge (router: Module + Journey, clarifying questions, Handoffs)
         ─▶ Module Agent (one per Module; loads one Agent Skill per Journey)
               ├─ chicago-data MCP (deterministic data tools: Core + Module namespaces)
               ├─ Tavily remote MCP (Search / Monitor / Entity / List / Research)
               └─ Subagents for heavy Capabilities (InsuranceComparator, LegalExplainer)
         ─▶ Post-generation grounding check ─▶ structured Capability output ─▶ UI panels
```

Facts come from tools and Claude only reasons about them. Numbers are never computed by the model.

## 6. Data (ADR-0002)

- **Hybrid:** curated datasets are ingested into Postgres; long-tail datasets are queried live through `query_dataset`, with responses cached.
- **Pipeline:** dlt (Socrata `:updated_at` incremental, Cook County Assessor) → `raw` → dbt `clean` (entity resolution: Address → Building → Parcel, Location → Ward / Community Area / tract) → dbt `serving`. Orchestrated by Dagster.
- **Curated for Housing (CDP):** Building Violations, Building Permits, 311 (post-Dec-2018), Crimes (Community Area level only; shown only when asked, D3), Boundaries – Wards (2023–) `p293-wvbd`, Community Areas, Building Code Scofflaw List, Vacant Buildings, House Share Prohibited Buildings List `7bzs-jsyj`, Zoning Districts, Affordable Rental Housing Developments, CPS attendance boundaries, CTA stations, Parks, DWM lead service line inventory, DOAH hearings (to verify). **From the Cook County Data Portal (CCDP):** Assessor parcels, characteristics, exemptions, Address Points. Warming/cooling centers come from DFSS/OEMC pages (no verified CDP dataset).
- **Ward is always computed by spatial join** from coordinates against the 2023 boundaries. Never trust a source's `ward` column.
- **Citywide summaries** (for comparisons) are computed even while detailed ingestion is limited to a bounded area.
- **Live `query_dataset` results are not AI-Ready.** They are always labelled Degraded/unverified in answers.
- **Coverage: citywide, all 77 Community Areas, from day one** (D1/D2). History is windowed so the first load stays tractable: Crimes and 311 cover the last 5 years; violations, permits and parcels cover all history. Dagster partitions by month, so backfills run in parallel and older history can be added later.
- **Dagster is kept from day one** (D1): asset lineage, partitions/backfills, schedules and sensors (Watches, Signals), and a dbt + dlt integration.
- **AI-Ready definition (CI-enforced):** resolved entities · YAML semantic contracts (from which tool descriptions are generated) · quality and freshness tests (a failing dataset is marked Degraded) · provenance on every row · pre-computed serving summaries · knowledge text chunked, embedded and versioned in pgvector · personal data masked.

## 6b. Resolve-or-Escalate (Core)

- Every request ends with one **Outcome**: Resolved, Escalated or Emergency, stored on the message or Journey Run step.
- An Escalation produces a **Handoff Packet** (department or 311 type, Location, description, attachments, what has been tried, expected next step, typical time to close from historical 311 data). The Resident submits it themselves today. It is the future contract with the City Operations context (see `/CONTEXT-MAP.md`).
- **Resolvability Analysis:** a dbt serving model over historical 311 data that classes each request type as informational, needs field work or needs a decision, with volumes by department. **"Closed" does not mean fixed** (it can mean duplicate, no violation found, or transferred). The model breaks down close codes and follow-on violations and hearings, and Handoff Packets quote the **share actually resolved**, not the median close time.
- **Escalation Registry:** a curated table of issue type → owner (City, County, State, federal, nonprofit), channel, expected outcome and hours. Examples: DOB via 311 for code issues; legal aid and tenant organizations for RLTO issues (no enforcing agency); CCHR for discrimination; Early Resolution Program / Sheriff for evictions; CPD for lockouts.
- **Emergency taxonomy (fixed routes, pre-written strings):** 911 (fire, danger, medical), Peoples Gas plus 911 (gas smell), CO alarm, 988 (self-harm, **hand off only, no counselling dialogue**, as required by IL Public Act 104-0054), the DV hotline, 311 "No Heat" request type with the heat-ordinance dates, utility shutoff (ICC moratorium, LIHEAP/CEDA), fire displacement (Red Cross, DFSS). 311 is never presented as an emergency service.
- **Metrics:** agent resolution rate is verified by follow-up ("did this solve it?" after N days), not self-reported.

## 7. Watches & Alerts

- Data Watches (diffs over `clean`) and Web Watches (Tavily Monitor) → `ops.change_events` → only Substantive Changes create an Alert → an LLM writes a personalised explanation → in-app inbox plus email (instant or digest). SMS and push later, behind a `Notifier` interface. Watches expire after 12 months unless renewed.

## 8. Database (one Postgres 16 with PostGIS and pgvector, one schema per concern)

| Schema | Tables |
|---|---|
| `app` | residents, accounts, profiles, profile_personas, saved_properties, conversations, messages, message_citations, journey_runs, journey_step_states, documents, watches, alerts, alert_deliveries, feedback, audit_log |
| `platform` | modules, journeys, capabilities, module_releases |
| `raw` | one table per source dataset, plus load metadata |
| `clean` | addresses, buildings, building_addresses, parcels, building_parcels, wards, community_areas, census_tracts, building_violations, building_permits, service_requests_311, crimes, vacant_buildings, scofflaw_buildings, affordable_rental_developments, business_licenses, help_centers |
| `serving` | building_dossier, parcel_summary, property_risk_summary, area_profile_by_community_area, ward_directory, … |
| `knowledge` | sources, source_versions, chunks (embedding vector column) |
| `ops` | ingest_runs, dataset_health, change_events, eval_runs |

## 9. Observability & evals

- **Self-hosted Langfuse v3** via OpenTelemetry. One trace per Resident turn, with spans for each agent, tool, MCP call and subagent. Tags: module, journey, capability, auth_mode, prompt/skill version, data snapshot version. Resident feedback is attached as a score.
- **Four eval layers:** (1) deterministic pytest checks of tools on a pinned snapshot, (2) Concierge routing, (3) per-Journey checks of tool calls, grounding, guardrails and an answer-quality rubric (LLM-as-judge, calibrated), including multi-turn scenarios, (4) online sampled scoring.
- **Eval gate:** a Module or Journey can't be enabled (`platform.module_releases`) until its suite passes in CI (initially routing ≥ 95%, grounding ≥ 95%, guardrails 100%).
- Golden items record which knowledge sources and versions they depend on. When a source changes, the affected items are flagged for review.

## 10. Guardrails

Emergency interrupt (911 / 988 / 311, pre-written strings) · legal content is cited, says "not legal advice" and gives a referral · financial content compares and explains without recommending a "best" option, with numbers from deterministic tools · unsupported claims are replaced with "I couldn't verify this" · banners for Degraded data · refusal to help with fair-housing discrimination (but questions *about* the law are answered) · no profiling of private individuals · fetched and uploaded content treated as data, with confirmation required before any write or send action. Implemented as Agent SDK hooks; each guardrail has an eval set with a 100% threshold.

Added after review: **fair-housing neutrality**. Area content uses the same fields and format for every area, with no rankings, no "safe/dangerous" and no demographics in Housing; proxy questions ("good for families like mine") are refused; a paired-area eval set must pass at 100%. **No lookups of tenants or applicants** (an FCRA risk); T-Entity covers businesses, LLCs and management companies only. **Sensitive attributes** (immigration status, DV, criminal record) are never asked for or stored. **Information, not advice:** clause flags say "may conflict with §X", and eviction and legal matters are routed to legal aid.

## 11. Languages (Q16 + D8)

- **Eval-gated (full T2 promise):** English and Spanish. The UI is in English and Spanish.
- **T1 strings** (emergency routes, life-safety Advisory templates) are **pre-translated and reviewed by a human** into every language on the current Chicago Language Access Ordinance list (to be verified from the official source as a build task), plus Haitian Creole and French.
- **Hard rule:** T1 content is **never machine-translated live**. If a Segment's language has no reviewed template, the Playbook engine sends English + Spanish plus a link to the official alert.
- **Other languages:** best-effort answers with an "AI-translated, sources are in English" notice. T2 answers link the official translated page when one exists. Citations stay in their original language.
- **Growth:** the next gated language is chosen from Civic Pulse usage by language (Polish and Chinese likely).

## 12. UX

Home (address search plus Journey cards) → Journey workspace (chat on one side; Journey Run timeline plus Capability panels on the other) → Inbox, My Properties, Watches, Documents. Capabilities return schema-typed output (Pydantic → JSON Schema → TypeScript), and each Module ships its own panel components.

## 13. Containers (docker compose profiles: `app`, `data`, `observability`)

`frontend` (Next.js, TS, Tailwind, shadcn, MapLibre) · `api` (FastAPI, Server-Sent Events) · `agent-worker` (Agent SDK pool fed from a Redis queue) · `mcp-chicago-data` (FastMCP) · `pipelines` (Dagster + dlt + dbt) · `db` (Postgres + PostGIS + pgvector) · `redis` · `langfuse` (web, worker, ClickHouse, its own Postgres, MinIO) · `mail` (Mailpit in dev). Tavily is the hosted remote MCP. Each service has its own multi-stage Dockerfile and runs as a non-root user. Secrets come from `.env` in dev and a secret manager in production.

**Repo layout:** `apps/frontend`, `apps/api`, `apps/agent-worker`, `services/mcp-chicago-data`, `data/` (dlt, dbt, dagster), `modules/<module>/`, `evals/`, `infra/`.

## 13b. Production deployment (ADR-0006)

Frontend → **Vercel**. api, agent-worker, mcp-chicago-data and Dagster → the same images on a **managed container host**. Postgres → **Neon** (PostGIS, pgvector, pg_trgm). Redis → **Upstash**. Traces → **Langfuse Cloud**. Local development keeps the full compose stack. Every value is configured through env vars or `/run/secrets`.

## 14. Rollout & build order

**Module queue (D9):** 1 Housing (Buyer, Renter, Landlord, Homeowner) + **Proactive engine with the Cold Snap Playbook** → 2 City Hall Decoded, ordered by real 311 volume (everyday services C-8 and Tickets, Fees & Bills C-7 first) → 3 Ready for Anything (remaining Playbooks, ordered by season) → 4 Main Street. Each Module needs its eval gate and red-teaming before it can be enabled.

**Modules not yet enabled:** the Concierge recognises the Module, gives a minimal T3 Escalation (official link + 311) and never improvises. The request is counted in Civic Pulse as **unserved demand**.

**Build slices today (cut from the bottom):**
0 Skeleton (compose, db, redis, api, frontend, langfuse, mailpit, auth-mode switch, sandboxed agent-worker)
1 Housing data (Dagster + dlt + dbt, citywide, contracts, tests, entity resolution)
2 chicago-data MCP (resolve_location, building dossier, area profile, query_dataset)
3 Agents (emergency classifier, Concierge, HousingAgent, Buyer skill, Risk Tiers + claim verifier, Langfuse traces)
4 UI (Home, Journey workspace, Dossier and Area panels, Citations, accessibility)
5 Evals + gate (routing, Buyer, guardrails, fair-housing pairs, emergency) ← **minimum product**
6 Renter + Landlord + Homeowner skills and evals
7 Proactive engine + **Cold Snap Playbook** (NWS Signal → Advisory, in-app + email)
8 Watches + Alerts (dbt snapshots, Notifier)
9 SMS channel + Navigator mode
10 Insurance Explainer + Document intake
11 Civic Pulse

## 15. Hardening (from the 2026-12-12 expert review)

### 15.1 Agent sandbox & isolation
- **Agent SDK tools are allowlisted to MCP tools only.** All Claude Code built-ins (Bash, Read, Write, Edit, WebFetch, …) are disabled. Each session runs in its own empty temporary working directory. Skills load through explicit `setting_sources` from a read-only path.
- **Egress allowlist** from `agent-worker`: Anthropic, Tavily and the internal MCP only. Database credentials are never in the worker's environment.
- **The model never supplies identity.** The worker injects `resident_id` from the authenticated session into MCP calls. `mcp-chicago-data` connects with a **read-only role** limited to `serving`, `clean` and `knowledge`. Resident-data tools use a separate role with **Postgres row-level security**.
- Tools that write or send anything need the Resident's explicit confirmation. An injection eval set covers malicious web pages and uploaded Documents.

### 15.2 Performance, cost & abuse
- **Targets:** first token under 3s at p95; full turn under 20s at p95.
- **Model per agent:** Haiku for the Concierge, the emergency classifier and the grounding check; Sonnet for Module Agents and subagents. Prompt caching on system prompts and skills.
- **Caps:** `max_turns` per agent; a token/spend budget per turn and per Resident per day; a **global daily spend cap with a kill switch**; a fixed-size worker pool.
- **Abuse:** Redis rate limits per cookie and per IP; Cloudflare Turnstile on anonymous chat; load shedding when the queue passes a set depth ("busy, try again").
- **Resilience:** a timeout and circuit breaker on every tool (Tavily, Socrata, Assessor); retries with backoff; fall back to cached or serving data with a staleness banner; a Socrata app token is always sent.

### 15.3 Entity resolution
- Address normalization with `usaddress` (plus local rules) against **Cook County Address Points**. Building ↔ Parcel links come from a spatial join of building footprints and parcels.
- Every match carries a **confidence score**. When a match is ambiguous, the Resident is shown candidates to choose from instead of a silent guess.

### 15.4 Watch correctness
- **dbt snapshots** (SCD2) over the watched `clean` tables provide the history to compare against. The Substantive Change rules run on the snapshots.
- An idempotency key `(watch_id, source_record_id, change_hash)` prevents duplicates. Alerts are suppressed during backfills.
- Alert text has a **template fallback** if the LLM output fails its checks. Emails include an unsubscribe link (CAN-SPAM).

### 15.5 Evals, made robust
- **Tavily and Socrata responses are recorded and replayed** in CI, so results are deterministic and cheap. Live runs happen nightly.
- At least 50 items per gated set. The LLM judge is calibrated against about 50 human-labelled items with a target agreement level, and a **different model** is used as judge.
- Thresholds of "100%" are met by deterministic checks where possible (emergency routing, refusals). Judge-based checks use a confidence bound, not a single run.
- Cadence: a smoke subset on each PR; the full suite nightly and whenever a Module changes.
- New gated sets: fair-housing paired areas, no profiling of tenants or applicants, prompt injection, 988 handoff, and emergency recall in English and Spanish.

### 15.6 Ops baseline
- **Alembic** owns `app`, `platform` and `ops`; **dbt** owns `raw`, `clean`, `serving` and `knowledge` transforms. There are separate DB roles per writer.
- Environments: local → staging → production. CI on GitHub Actions (lint, tests, dbt build, eval smoke, accessibility checks, image builds).
- Nightly `pg_dump` with restore tested; uptime and error alerting (Sentry plus a health endpoint); SLO: 99.5% of turns get a successful answer.
- Later: dbt runs against a replica or separate warehouse DB so rebuilds don't compete with the app.

### 15.7 Privacy program
- A **data inventory and retention schedule** per table, covering Langfuse traces (e.g. 30 days raw, then masked), conversations, Documents (90 days on an Account; **24h for anonymous uploads**) and eval items.
- **Personal data is redacted before sending to Langfuse and Tavily.** The Resident's address is sent to Tavily only when the Capability needs it.
- "Delete my data" cascades to traces, eval items and Documents. Deletions are written to `audit_log`.
- Documents use envelope encryption (KMS, one key per Document). Uploads are scanned with ClamAV and limited by MIME type and size.
- No facial or voice biometrics on any upload (BIPA). A breach response runbook (IL PIPA notice duties). A published privacy notice and subprocessor list (Anthropic, Tavily, email provider, hosting). A policy for law-enforcement requests.
- 13+ age gate in the terms; if a user under 13 is detected, their data is deleted (COPPA).
- 311 data is shown as delayed, aggregated counts with small buildings suppressed. Crimes are never attached to a Building.

### 15.8 Accessibility
- **WCAG 2.1 AA as a CI gate** (axe and Playwright), next to the eval gate. Maps have text equivalents, streamed chat uses `aria-live`, and Alert emails are accessible.

### 15.9 Governance & transparency
- A named **accountable owner** and a RACI for the product, Module owners, data and safety.
- **Change review** for model, prompt, skill and knowledge-base changes, linked to eval runs (mapped to NIST AI RMF functions).
- A **"Report a wrong answer"** button linked to the trace, with a correction SLA; an incident log; a public transparency page (model card, data sources, limits).
- Legal and program knowledge sources have an **expiry date**: when it passes, they become Degraded until reviewed.

### 15.10 Not the City
- **Name: Zeus.** Tagline: "Home stuff, made clear." **Operator:** the project owner (accountable owner) for now, shown in the footer and on the transparency page; a nonprofit or fiscal sponsor later. Counsel reviews the Data Portal indemnity before public launch. Name and trademark clearance check is pending.
- Revised 2026-12-12 (product owner): **no "unofficial / not affiliated" wording in the product or docs.** Kept: neutral data-source attribution, "general information, not legal, insurance or inspection advice", the per-answer "AI-generated" label, and an internal agent rule never to claim to speak for the City. ⚠ Counsel to confirm whether the Data Portal terms of use require a specific disclaimer before public launch. No City seal (Municipal Code §1-8-100), no City-style branding, no .gov-like domain.
- Each source's license (CDP indemnity, CTA, Cook County) must be reviewed by counsel before public launch.

### 15.11 Tavily capability check
- The slide's **Monitor, Entity and List** skills need confirming against the Tavily API and MCP on the day. If any is missing, the fallbacks are:
  - Web Watch = a scheduled `extract` plus a content-hash diff.
  - T-List = `search` plus structured extraction.
  - T-Entity = `search` plus `extract` plus an entity-profile prompt.

## 16. Proactive layer: Signal → Playbook → Advisory (Q19)

- **Signals** are ingested by Dagster sensors and schedules: NWS alerts API, AirNow, CDP event and closure permits, CDOT closures, Clerk eLMS (ordinances), the civic calendar (tax appeal windows, city sticker, winter parking ban, licence renewals), and data trends (e.g. a spike in 311 "no heat" requests in a Community Area). Stored in `ops.signals` with source, severity, geometry and validity window.
- **Playbooks** are versioned files in `playbooks/<name>/` (YAML plus templates), synced to `platform.playbooks` / `platform.playbook_versions`. Each step has a phase (before/during/after), targeting, Impact Level, actions and an approval class. Each Playbook has its own eval set and must pass the gate before it can be enabled.
- **Advisories:** one LLM-written variant per Segment (area × persona × language), then deterministic fan-out. **Life-safety Playbooks** use pre-approved templates and relay official alerts (NWS, OEMC/NotifyChicago) with a link; we never write our own emergency instructions. **Non-emergency Playbooks** need a human to approve each variant before sending.
- **Opt-in only**, per category and per area (`app.advisory_subscriptions`). Quiet hours apply except for life-safety. Advisories have their own rate limits, separate from Alerts.
- **Tables:** `ops.signals`, `platform.playbooks`, `platform.playbook_versions`, `app.advisory_subscriptions`, `app.advisories` (signal, playbook version, segment, variant text, approver), `app.advisory_deliveries`.
- **Initial Playbooks:** flash flood / sewer backup, extreme heat, cold snap (incl. heat ordinance and utility shutoff protection), wildfire smoke, large gatherings (before: closures, parking, transit; after: cleanup and reporting), civic calendar.

## 17. Responsible AI: Risk Tiers (ADR-0003)

- **T1 Life-safety:** templates and fixed routes only; two-person approval; 100% gate; kill switch per Playbook.
- **T2 Rights, money and eligibility:** sources must be official or vetted. A **claim verifier** (Haiku/Sonnet entailment check of each claim against the cited passage) removes unsupported claims or abstains and escalates. Numbers and deadlines come only from structured data or quotes. Weekly sampled human review.
- **T3 General:** Citations plus the grounding check; sampled online evals.
- **Source trust levels** stored on `knowledge.sources.trust_level`: official > vetted nonprofit > news > web. Conflicting sources are shown, not resolved silently.
- **Traceability:** `messages` and `advisories` store model, prompt/skill/Playbook version, source versions and snapshot ID. `app.claim_deliveries` (claim hash → resident, message or advisory) makes corrections possible within the retention window.
- **Correction broadcast:** `ops.incidents` → affected recipients → a Correction through the original channel → a regression eval item.
- **Red-teaming** each Module and Playbook before first release. **Labels shown to Residents:** "AI-generated", source trust label, data updated date.
- Kill switches per Module, Journey and Playbook in `platform`, controllable without a deploy.

## 18. Civic Pulse: insight for government (Q21)

- A dbt `insights` schema builds weekly aggregates from `messages` (via topic classifier labels only, never raw text), Outcomes, Escalations, Abstentions (→ Information Gaps), Advisory deliveries and Resolution follow-ups.
- **Small-cell suppression** (k ≈ 20 Residents) is enforced in dbt with a test that fails the build if any published cell is below k. Cells that could identify a single Building are always suppressed.
- Outputs: a public Civic Pulse page (frontend), a downloadable open dataset, and an opt-in weekly ward digest email.
- No unsuppressed access by default. Any exception needs a formal agreement, an ethics review and its own ADR.

## 19. Reach: Channels & Navigator mode (Q22)

- **Web:** mobile-first installable app (today).
- **SMS (first release):** Twilio short code with double opt-in ("YES"), STOP/HELP handling (TCPA/CTIA). Carries Advisories, Alerts, T3 questions and Handoff Packets. T2 gets a link or Escalation; T1 gets the fixed template. Inbound SMS goes through the same emergency classifier → Concierge pipeline through a `Channel` adapter. Container: `apps/api` gets a `/channels/sms` webhook, and outbound sending goes through the `Notifier` interface.
- **Voice:** later, with its own safety and eval work.
- **Navigator mode (first release):** `app.partner_organizations`, `app.navigators` (verified staff accounts with a role), `app.navigator_sessions` (consent recorded, nothing kept after the session ends: the session's Conversation and Documents are deleted when it closes, and only aggregate Outcome counts remain). Results can be printed or texted to the Resident. **No organization-level case view.**
- Authorization roles: `resident`, `navigator`, `org_admin`, `operator`, `playbook_approver`, `safety_reviewer`.
