# Data tools read Socrata live by default, behind a `DATA_MODE` switch

**Status:** Accepted · **Date:** 2026-12-12

## Context

The data tools (`resolve_location`, `get_building_dossier`, `get_area_profile`, `get_area_crime_facts`) were designed to read `serving.*` tables built by a warehouse pipeline (dlt ingestion → dbt clean/serving models, contracts §2). That pipeline needs a full first load (311 for 13 months, crimes for 5 years, full history elsewhere), entity resolution between Addresses, Buildings and Parcels, dbt tests, and a running Dagster. Until all of that works end to end, every tool returns `not_found` or `degraded`, and nothing can be demoed or evaluated.

The Chicago Data Portal and Cook County Open Data are both Socrata portals. They answer server-side SoQL (`$select`, `$where`, `$group`, spatial `intersects`/`within_circle`) quickly enough to build each tool's answer in a handful of aggregate queries.

## Decision

`zeus-data` picks the source per call from **`DATA_MODE`** (`zeus_data.modes`, `@data_mode(...)`). Function signatures and output models do not change:

| Mode | Behaviour |
|---|---|
| **`live`** *(default)* | Socrata twins in `zeus_data.realtime`. No database needed (`conn` may be `None`). |
| `auto` | Uses the warehouse when the function's serving tables exist **and** every required dataset is `fresh` in `serving.dataset_health`. Otherwise it reads live. A warehouse error falls back to live, and a live outage falls back to an existing warehouse table. Warehouse work runs inside a SAVEPOINT, so a failure never poisons the caller's connection. |
| `warehouse` | Only `serving.*`. With no connection it returns `database_error`. It never goes live silently. |

Every result carries `source_mode` (`live` / `warehouse`). Live reads report `data_health` as `fresh` with `last_ingested_at = now`, or `degraded` for any dataset whose call failed.

The rest of the platform keeps its own path. Live conditions, insurance averages and insurance providers are Dagster assets on RUNNING schedules (ADR-0007). They write to `serving.*` whatever the mode.

## Options considered

| | **A. Live by default + switch (chosen)** | B. Warehouse only | C. Live only |
|---|---|---|---|
| Works before the pipeline is finished | yes | no | yes |
| Entity resolution, dbt quality gates | in `warehouse` / `auto` | yes | never |
| Latency per tool call | 1–3 s (parallel queries, TTL cache) | < 100 ms | 1–3 s |
| Depends on portal uptime and rate limits | yes, or falls back in `auto` | no | yes |
| Path back to the warehouse | flip `DATA_MODE` | — | rewrite |

## Consequences

- **No full entity resolution or quality gates in live mode.** Buildings are matched to City records by normalised address strings (`number + direction + name`, with and without the street type). They are not matched through the dbt linkage with `match_method`/`match_confidence`, so a dossier can miss records filed under an odd address variant. Nothing passes dbt tests or contracts first.
- Fair-housing and privacy rules are enforced in `zeus-data` itself, so they hold in every mode. These include the 311 counts < 3 suppression, citywide context without ranking, crime only on request, and taxpayer names withheld for private individuals.
- **Rate limits and the app token.** Anonymous Socrata access is throttled. Set `SOCRATA_APP_TOKEN`, which is sent as `X-App-Token` and never logged. Requests retry on 429/5xx with backoff, inside the overall `TOOL_TIMEOUT_SECONDS` budget.
- **TTL cache.** An in-process cache (`DATA_LIVE_CACHE_SECONDS`, default 600, 0 disables) is keyed by function, mode, portal domains and arguments. Errors and degraded results are never cached. Figures can therefore be up to 10 minutes old, and each API or MCP process has its own cache.
- **SoQL safety.** Every user-derived value reaches SoQL only as an escaped literal (`realtime.client.lit`) or as a validated number. `query_dataset` keeps its allowlist, which excludes crimes and parcel addresses.
- The warehouse pipeline (dlt + dbt) is **paused** on branch `wip/warehouse-pipeline`. When it lands, switch to `auto` first, then to `warehouse` once dataset health is reliably `fresh`.
