# Build contracts — slices 1–4

These are the interfaces between workstreams built in parallel. **Changing a contract
requires updating this file in the same commit.** Domain terms are defined in
[`/CONTEXT.md`](../CONTEXT.md).

## 0. Verified sources (checked 2026-12-12 against the Socrata API)

| Key | Portal | Dataset id | Name | Notes |
|---|---|---|---|---|
| `chi_building_violations` | data.cityofchicago.org | `22u3-xenr` | Building Violations | full history; `violation_last_modified_date` for incremental loads |
| `chi_building_permits` | data.cityofchicago.org | `ydr8-5enu` | Building Permits | full history |
| `chi_311` | data.cityofchicago.org | `v6vf-nfxy` | 311 Service Requests | post-Dec-2018; **initial load = last 13 months**; `last_modified_date` incremental |
| `chi_crimes` | data.cityofchicago.org | `ijzp-q8t2` | Crimes – 2001 to Present | **5-year window**; `updated_on` incremental; Community Area level only |
| `chi_wards_2023` | data.cityofchicago.org | `p293-wvbd` | Boundaries – Wards (2023–) | geometry `the_geom` |
| `chi_community_areas` | data.cityofchicago.org | `igwz-8jzy` | Boundaries – Community Areas | `area_numbe`, `community` |
| `chi_scofflaw` | data.cityofchicago.org | `crg5-4zyp` | Building Code Scofflaw List | |
| `chi_vacant_violations` | data.cityofchicago.org | `kc9i-wq85` | Vacant and Abandoned Buildings – Violations | |
| `chi_house_share_prohibited` | data.cityofchicago.org | `7bzs-jsyj` | House Share Prohibited Buildings List | has `pin` |
| `chi_affordable_rental` | data.cityofchicago.org | `s6ha-ppgi` | Affordable Rental Housing Developments | |
| `cc_parcel_universe` | datacatalog.cookcountyil.gov | `nj4t-kc8j` | Assessor – Parcel Universe | latest `year`, `triad_name = 'City'` |
| `cc_parcel_addresses` | datacatalog.cookcountyil.gov | `3723-97qp` | Assessor – Parcel Addresses | latest `year`; `mail_address_name` = **Taxpayer of Record** (not owner) |
| `cc_address_points` | datacatalog.cookcountyil.gov | `78yw-iddh` | Cook County Address Points | filter `placename`/`post_comm` = Chicago |
| `cc_res_characteristics` | datacatalog.cookcountyil.gov | `x54s-btds` | Assessor – Residential Improvement Characteristics | `char_yrblt`, `char_apts`, … |

Every **clean** row carries provenance columns: `_source_dataset` (dataset id),
`_source_record_id`, `_ingested_at` (timestamptz). Record URL pattern:
`https://{portal}/resource/{dataset_id}.json?{id_field}={record_id}`.

## 1. Entity model in the warehouse (ADR-0002, simplified for v1)

- **Parcel** = 14-digit PIN (`pin14`).
- **Building** = `pin10` (the first 10 digits of the PIN). Condo units share their building's
  `pin10` and differ only in the last 4 digits. `building_id = pin10`.
  _Known v1 limitation:_ several structures on one land parcel collapse into one Building.
- **Address** = normalized street address from Address Points + Assessor parcel addresses,
  linked to a `pin14` → Building.
- City records (violations, 311, permits, vacancy) link to a Building by **normalized-address
  match**, falling back to the **nearest address point within 25 m** of the record's coordinates.
  Every link stores `match_method` (`address` | `spatial` | `pin`) and `match_confidence` (0–1).
- **Ward** and **Community Area** always come from a spatial join against `chi_wards_2023` and
  `chi_community_areas`. Never trust a source's `ward` column.

## 2. Serving tables (schema `serving`) — produced by the data pipeline, read by the `zeus-data` library

All tables include `data_as_of timestamptz`. Types are Postgres types.

### `serving.address_index` (one row per address)
`address_id text pk, normalized_address text, street_number text, street_dir text, street_name text,
street_type text, unit text null, zip text, lat float8, lon float8, geom geometry(Point,4326),
building_id text null, pin14 text null, ward int, community_area_number int, community_area_name text,
census_tract text null, match_confidence float8, data_as_of timestamptz`
Indexes: GIN trigram on `normalized_address`, GiST on `geom`.

### `serving.building_dossier` (one row per Building)
`building_id text pk, pin10 text, primary_address text, addresses text[], lat float8, lon float8,
ward int, community_area_number int, community_area_name text,
year_built int null, building_class text null, num_units int null, parcel_count int,
violations_total int, violations_open int, violations_last_5y int, last_violation_date date null,
open_violations jsonb,        -- [{violation_code, description, status, violation_date, source_record_id}] max 25, newest first
permits_last_10y int, last_permit_date date null,
recent_permits jsonb,         -- [{permit_number, permit_type, work_description, issue_date, source_record_id}] max 15
is_scofflaw bool, scofflaw_list_date date null,
vacant_violations int, house_share_prohibited bool,
sr311_12m_by_type jsonb,      -- {sr_type: count} for the 12 months ending 30 days ago; any count < 3 omitted (anti-retaliation)
taxpayer_of_record text null, -- Assessor mail_address_name; label as "taxpayer of record", never "owner"
source_freshness jsonb,       -- {dataset_key: last_ingested_at}
data_as_of timestamptz`

### `serving.parcel_summary` (one row per Parcel)
`pin14 text pk, building_id text, property_class text, township_name text, year_built int null,
bldg_sf int null, land_sf int null, beds int null, apts int null, taxpayer_of_record text null,
assessor_year int, data_as_of timestamptz`

### `serving.area_profile` (one row per Community Area)
`community_area_number int pk, community_area_name text, buildings_count int,
violations_open_per_100_buildings float8, permits_new_construction_12m int,
sr311_12m_top_types jsonb,    -- [{sr_type, count}] top 10, 12 months ending 30 days ago
sr311_water_in_basement_12m int,
affordable_developments int, affordable_units int,
reporting_caveat text,        -- fixed text: 311 volume reflects reporting habits, not only conditions
source_freshness jsonb, data_as_of timestamptz`
**No crime data, rankings or demographics here** (D3).

### `serving.area_crime_facts` (shown only when asked — D3)
`community_area_number int, year int, category text check (category in ('violent','property','other')),
incidents int, primary key (community_area_number, year, category)`
Last 5 full years plus year-to-date. The category mapping comes from `primary_type` and is documented in the dbt model.

### `serving.citywide_summary`
`metric text pk, value float8, unit text, data_as_of timestamptz`
(e.g. `violations_open_per_100_buildings`, `sr311_water_in_basement_12m_per_area_median`)

### `serving.dataset_health`
`dataset_key text pk, dataset_id text, portal text, last_ingested_at timestamptz,
source_rows_updated_at timestamptz null, row_count bigint, freshness_sla_hours int,
status text check (status in ('fresh','stale','degraded'))`

Owner: role `zeus_pipelines`. `zeus_mcp` and `zeus_app` get SELECT automatically (default privileges).

## 3. `zeus-data` library + MCP tools (server `chicago-data`)

There is one query library, `packages/zeus-data` (Python), used by **both** the MCP server and the API.
It is pure functions over a SQLAlchemy connection, so it can be unit-tested against a fixture DB.

Every tool or function result includes:
`citations: [{dataset_key, dataset_id, title, url, record_ids: [..] | null, as_of}]`
and `data_health: [{dataset_key, status, last_ingested_at}]`. If any required dataset is not
`fresh`, the result includes `degraded: true`.

| Function / MCP tool | Input | Output (besides citations/health) |
|---|---|---|
| `resolve_location` | `query: str` | `status: resolved\|ambiguous\|not_found\|outside_chicago`, `candidates: [{address_id, normalized_address, building_id, pin14, ward, community_area:{number,name}, lat, lon, confidence}]` (max 5) |
| `get_building_dossier` | `building_id: str`, `pin14: str \| null` | the `building_dossier` row (+ the `parcel_summary` row if `pin14`), with `sr311_12m_by_type` and `taxpayer_of_record` **labelled** |
| `get_area_profile` | `community_area_number: int` | the `area_profile` row + matching `citywide_summary` metrics for context (no ranking) |
| `get_area_crime_facts` | `community_area_number: int` | rows from `area_crime_facts` + fixed `caveat` text + CPD data link. Tool description: *"Call ONLY when the resident explicitly asks about crime or safety. Never compare areas."* |
| `query_dataset` | `dataset_key` (allowlist from §0), `where: str \| null` (SoQL), `select: str \| null`, `limit ≤ 50` | live Socrata rows; **always** `degraded: true`, `live: true` |
| `list_dataset_health` | — | `serving.dataset_health` rows |

Errors are returned as `{error: {code, message}}`, never raised as stack traces. Timeouts come from `TOOL_TIMEOUT_SECONDS`.

**Data modes ([ADR-0008](adr/0008-live-data-mode-switch.md)).** `DATA_MODE` selects the source of the four entity tools (`resolve_location`, `get_building_dossier`, `get_area_profile`, `get_area_crime_facts`): `live` *(default)* builds the same output models from server-side Socrata queries (`zeus_data.realtime`; `conn` may be `None`); `auto` uses `serving.*` when the tables exist and their datasets are `fresh`, else live; `warehouse` reads `serving.*` only (no connection → `database_error`). Results carry `source_mode`. Live results are cached in-process for `DATA_LIVE_CACHE_SECONDS` (key = function + mode + portal domains + arguments; errors and degraded results are not cached). Live mode has no entity resolution or dbt quality gates. Privacy and fair-housing rules (311 < 3 suppression, no ranking, taxpayer names of individuals withheld) apply in every mode. `get_live_conditions`, `get_insurance_providers` and `/v1/insurance/averages` always read the tables that the scheduled Dagster assets write.

### 3.1 Implementation details (binding, as built in slice 2)

- **Output models** live in `zeus_data.models` (`ResolveLocationResult`, `BuildingDossierResult`,
  `AreaProfileResult`, `AreaCrimeFactsResult`, `QueryDatasetResult`, `DatasetHealthResult`,
  `ErrorResult`). Each MCP tool's `outputSchema` is `anyOf[<Result>, ErrorResult]` (not wrapped
  in `{result: …}`). The API publishes the same models in its OpenAPI schema.
- **Error codes:** `invalid_input`, `not_found`, `dataset_not_allowed`, `invalid_query`,
  `timeout`, `upstream_error`, `database_error`, `internal_error`. The API maps them to HTTP
  400/404/400/400/504/502/503/500 and keeps the `{error:{code,message}}` body.
- **Labelled fields in the dossier:** `taxpayer_of_record` is an object
  `{label: "Taxpayer of record", value, explanation, source_dataset_key: "cc_parcel_addresses"}`
  (on `building` and on `parcel`); `sr311_12m_by_type` is `{label, counts: {sr_type: n}, note}`.
  **Privacy (2026-12-12):** `value` is shown only when the name is clearly an organisation
  (LLC, INC, CORP, TRUST/TR, BANK, CONDO/ASSN, CHURCH, CITY OF CHICAGO, … — `zeus_data.privacy`);
  otherwise `value: null` and `explanation` says a private individual's name is withheld and points
  to the Cook County Assessor's website. When unsure, the name is withheld. The raw name never appears
  elsewhere in the result.
  Counts below 3 are dropped again by `zeus-data` even if the pipeline stored them.
- **Health:** a required dataset with **no** `serving.dataset_health` row is reported as
  `status: "degraded"` (`last_ingested_at: null`) and makes the result `degraded: true`.
  Required datasets per function are listed in `zeus_data.registry.REQUIRED`.
- **Citations:** `url` is the §0 record URL when exactly one record is cited, otherwise the
  dataset page `https://{portal}/d/{dataset_id}`. `as_of` prefers the row's
  `source_freshness[dataset_key]`, then `dataset_health.last_ingested_at`. The id field used in
  record URLs is `id` for violations/permits/crimes and `sr_number` for 311, so the pipeline's
  `_source_record_id` must hold those values.
- **`query_dataset` allowlist = §0 minus `chi_crimes` and `cc_parcel_addresses`.** Live crimes
  would expose block-level incidents and invite area comparisons (D3); live Assessor addresses
  would allow free-text search for taxpayer names (no profiling of private individuals, §10).
  `limit` is clamped to 1–50 (`limit` in the result is the applied value). `where`/`select`
  are capped at 1000 characters.
- **`resolve_location`** also accepts `"lat, lon"` (snaps to the nearest address within 60 m).
  `outside_chicago` is returned for a non-Chicago ZIP, a non-Illinois state, a known suburb
  name, or coordinates outside the city's bounding box. A fuzzy (pg_trgm) match auto-resolves
  only when the house number matches and it clearly beats any other Building; otherwise
  `ambiguous`. Candidates are de-duplicated per Building.
  **Street-name aliases (2026-12-12):** `zeus_data.street_names` gives one canonical key per
  street name, used on both the query and the matched records: split prefixes are merged
  (`LA SALLE`↔`LASALLE`, `DE KOVEN`↔`DEKOVEN`, `MC CLURG`↔`MCCLURG`, `O BRIEN`↔`OBRIEN`, …),
  `SAINT X`↔`ST X`, and a small alias table (`LAKE SHORE`↔`DUSABLE LAKE SHORE`,
  `KING`/`MLK`/`MARTIN LUTHER KING`↔`DR MARTIN LUTHER KING JR`). Lookups try every known spelling
  (warehouse `normalized_address = any(...)`; live SoQL `in (...)`, each literal escaped, max 8),
  and a record whose canonical address equals the query's counts as an exact match. Live dossier
  lookups in City datasets match every spelling of the building's street name too.
- **`get_area_profile`** `citywide_context`: every `citywide_summary` metric whose name equals
  or starts with (`<field>_`) a numeric `area_profile` field, tagged with `context_for: <field>`.
- **`get_area_crime_facts`** rows are `{year, category, incidents, is_year_to_date}`, plus
  fixed `caveat` text (`zeus_data.CRIME_CAVEAT`) and `cpd_data_url` (the Crimes dataset page).
  `zeus-data` does not read `data_as_of` from `area_crime_facts` or `dataset_health`, so the
  pipeline may include or omit it there.

## 4. API ↔ frontend

Base: `API_PUBLIC_URL` (browser) / `API_INTERNAL_URL` (server-side). JSON, UTF-8.
Anonymous Residents are identified by an httpOnly signed cookie `zeus_rid` lasting 30 days (issued by the API).

### Read endpoints (owned by the data workstream; served from `zeus-data`)
- `GET /v1/locations/resolve?q=` → `resolve_location` output
- `GET /v1/buildings/{building_id}/dossier?pin14=` → `get_building_dossier` output
- `GET /v1/areas/{community_area_number}/profile` → `get_area_profile` output
- `GET /v1/datasets/health` → `list_dataset_health` output

### Conversation endpoints (owned by the agent workstream)
- `POST /v1/conversations` `{journey?: "buyer"|"renter"|"landlord"|"homeowner"}` → `{conversation_id}`
- `POST /v1/conversations/{id}/messages` `{text, address_id?}` → **`text/event-stream`**, with these events:

| event | data |
|---|---|
| `status` | `{stage: "safety"\|"routing"\|"tools"\|"writing"\|"verifying", label}` |
| `emergency` | `{route: {name, phone, url}, message}`: render immediately, above everything else |
| `token` | `{text}`: streamed answer text |
| `panel` | `{type: "building_dossier"\|"area_profile"\|"area_crime_facts"\|"checklist"\|"escalation", data}` where `data` is the matching function output, or a checklist/Handoff Packet |
| `citation` | `{id, title, url, trust_level: "official"\|"vetted"\|"news"\|"web", as_of}` |
| `done` | `{outcome: "resolved"\|"escalated"\|"emergency", risk_tier: "T1"\|"T2"\|"T3", message_id, trace_id, module?, journey?}` (`module`/`journey` are present once routing has happened; absent on emergencies) |
| `error` | `{code, message}` |

- `POST /v1/messages/{message_id}/feedback` `{rating: "up"|"down", comment?}` and `POST /v1/messages/{message_id}/report` `{reason}` ("Report a wrong answer").

The frontend must work against a **mock implementation** of all of the above when
`NEXT_PUBLIC_MOCK_API=true`. Fixtures live in `apps/frontend/src/mocks/`.

### 4.1 Panel payloads and footnotes (resolved 2026-12-12)

- A `panel` event's `data` is **exactly** the zeus-data result object (the same JSON the read endpoints return). For example, `building_dossier` = `BuildingDossierResult` (`{building, parcel, message, citations, data_health, degraded}`), `area_profile` = `AreaProfileResult` (`{profile, citywide_context, …}`), and `area_crime_facts` = `AreaCrimeFactsResult` (`{community_area_number, rows, caveat, cpd_data_url, …}`).
- `taxpayer_of_record` = `{label: "Taxpayer of record", value, explanation, source_dataset_key}`. `sr311_12m_by_type` = `{label, counts: {sr_type: n}, note}`.
- `GET /v1/datasets/health` → `{datasets: [...], citations, data_health, degraded}`.
- **Footnotes:** answer text marks a citation inline as `[^<citation id>]` (e.g. `[^c1]`). The matching `citation` event may arrive after the token that references it.
- `checklist` data: `{title, items: [{id, text, detail?, done?, citation_ids?}]}`.
- `escalation` data (Handoff Packet): `{title?, party: {name, kind?, phone?, url?, hours?}, jurisdiction?, request_type?, location?, description, already_tried?, attachments?, what_happens_next}`.
- `next_step` data (the **bolt of clarity**: the single most important action, shown first): `{title, detail, action: {label, url | null} | null}`.
- `live_conditions` data: see §5.

## 5. Live conditions via Tavily (radon and other live parameters)

**Topics:** `radon`, `air_quality`, `weather_alerts`, `flooding`, `extreme_temperature`, `utility_outages`, `insurance_costs`.

**How it flows:**

```
Dagster schedule (per topic cadence)
  → Tavily Search/Extract, restricted to an allowlist of domains per topic
  → normalise (headline, cited summary, sources; level only from the structured NWS API)
  → serving.live_conditions (provenance, retrieved_at, trust level)
  → zeus-data get_live_conditions
  → MCP tool + GET /v1/areas/{n}/live-conditions
  → panel "live_conditions"
```

| Topic | Source | Cadence | Level |
|---|---|---|---|
| radon | **IEMA feature service** (official): server-side ZIP aggregates only (count, mean, share ≥ 4 pCi/L); ZIPs with < 20 tests suppressed; plus a citywide row | monthly | always `unknown` by design (IEMA: the data must not decide whether a home needs testing; every home should be tested). Exact share in `metric` |
| air_quality | **AirNow** official reporting-area file (Illinois EPA), keyless | hourly | AQI category: Good → low · Moderate → moderate · USG and worse → high. Exact AQI in `metric` |
| utility_outages | **Tavily** (comed.com, peoplesgasdelivery.com, last day only) | 15 min | always `unknown`; if nothing recent is found, an explicit "no recent reports" row links the official outage map (stale rows are never kept) |
| insurance_costs | **Tavily** (insurance.illinois.gov, naic.org, iii.org; last year) | monthly | always `unknown`; "averages, not quotes". Per-area averages are not published, so `/v1/insurance/averages` returns an empty list plus a cited citywide note |
| weather_alerts | **NWS alerts API** (`api.weather.gov/alerts/active?zone=ILC031`) | 15 min | Warning/Emergency → high · Advisory/Watch/Statement → moderate · none → low |
| extreme_temperature | NWS (heat/cold/wind chill/freeze events) | hourly | as above |
| flooding | NWS (flood events) | daily | as above |

**Why levels are `unknown` for Tavily topics:** the first real run showed that reading risk levels out of free web text is unsafe. An unrelated "72%" was read as a radon rate, and a page describing warning criteria was read as an active warning. Levels therefore come **only** from structured official APIs.

### `serving.live_conditions`
`scope text check (scope in ('community_area','zip','citywide')), scope_key text, topic text, headline text,
summary text, level text check (level in ('low','moderate','high','unknown')), metric_name text null,
metric_value float8 null, metric_unit text null, sources jsonb,   -- [{title, url, trust_level, published_at}]
retrieved_at timestamptz, expires_at timestamptz, primary key (scope, scope_key, topic)`

### `get_live_conditions(community_area_number: int | None, zip: str | None, topics: list[str] | None)`
Returns `{location: {community_area_number, community_area_name, zip}, conditions: [{topic, headline, summary, level, metric: {name, value, unit} | null, sources, retrieved_at}], citations, data_health, degraded: true, live: true}`.
Lookup falls back from the most specific scope to citywide. Rows past `expires_at` are flagged `degraded`.

**Rules:** live web data is always `degraded: true, live: true` and is shown with `retrieved_at` and its sources. Life-safety topics (weather alerts, extreme temperature) **link to the official alert and never replace it** (Q19). Tavily is never called from the browser, the API or the MCP server. It is called by the agent-worker (live Q&A) and by Dagster (scheduled live conditions, Web Watches, knowledge ingestion). See `docs/architecture/high-level.md` §Tavily.

### 4a. Frontend-proposed read endpoints (mocked in `apps/frontend/src/mocks/`; pending backend)

Used by the home page's Neighborhoods section. Same envelope rules as §3; either may return `{error: {code, message}}`.

- `GET /v1/areas/{community_area_number}/report?mode=rent|buy` → `{next_step: {title, detail, action: {label, url|null}|null}, area_profile: <get_area_profile result>, live_conditions: <live_conditions panel data>}` (the Neighborhood "home report"; `next_step` is the bolt of clarity shown first).
- `GET /v1/insurance/averages` → `{averages: [{community_area_number, community_area_name, homeowners_annual_usd, renters_monthly_usd}], note, as_of, citations, data_health, degraded}` ("Averages, not quotes"; the UI lists areas alphabetically, never ranked).

### 4a.1 Insurance averages: as built (product decision 2026-12-12)

`GET /v1/insurance/averages` → `{averages: [{community_area_number, community_area_name, homeowners_annual_usd, renters_monthly_usd, basis}], official: {homeowners_annual_usd, renters_annual_usd, renters_monthly_usd, condo_annual_usd, data_year, source}, estimates: [{line, annual_usd, monthly_usd, source: {url, title, trust_level: "web"}}], note, as_of, citations, data_health, degraded}`.

- **Official:** NAIC Homeowners Report, Illinois averages for HO-3 (homeowners), HO-4 (renters) and HO-6 (condo). A figure is published only if `premium / exposure` matches NAIC's stated average within $2, using the state's own exposure column (`data/pipelines/src/zeus_pipelines/insurance_averages.py`). Every neighborhood row shows this figure with its `basis`, because no official source publishes per-neighborhood averages.
- **Estimates:** Chicago-wide averages from quote-comparison sites (`thezebra.com`, `insurify.com`, `insurancequotes.com`, `valuepenguin.com`, `policygenius.com`). Each figure is kept separately with its source, trust `web`, and only within a plausible range. Never blended with official figures, never ranked, never a recommendation.

## 6. Insurance providers (top 10 by Illinois market share)

Neutral directory (ADR-0005: no recommendation, no affiliate links, no paid placement). It is **ordered by official Illinois homeowners market share**, and the ordering rule is always displayed.

### `serving.insurance_providers` (one row per insurer group, max 10 per line of business)
`line text check (line in ('homeowners','renters')), rank_by_market_share int, insurer_name text, naic_group_code text null,
market_share_pct float8 null, market_share_year int null, market_share_source_url text,
writes_new_policies_il text check (in ('yes','no','unknown')),
products jsonb,              -- {"ho3": bool|null, "ho6_condo": bool|null, "renters": bool|null, "sewer_backup_endorsement": bool|null}
complaint_index float8 null, complaint_index_year int null, complaint_source_url text null,  -- NAIC (1.00 = national average)
average_premium_usd float8 null, average_premium_source_url text null,                     -- ONLY if an official source publishes it
official_site_url text, sources jsonb, retrieved_at timestamptz, expires_at timestamptz,
primary key (line, insurer_name)`

Every value is sourced (Tavily search/extract with domain allowlists: naic.org, content.naic.org, insurance.illinois.gov, plus each insurer's own official domain for product facts). Unknown stays `null` or `unknown`; nothing is estimated.

### `get_insurance_providers(line: "homeowners"|"renters" = "homeowners")` → MCP tool + `GET /v1/insurance/providers?line=`
`{line, ordering_rule: "By Illinois market share (NAIC <year>); not a recommendation", providers: [row…], citations, data_health, degraded: true, live: true}`

### 6.1 As built (2026-12-12)
- **Market share source:** NAIC *Market Share Reports for Property/Casualty Groups and Companies by State* (PDF, content.naic.org), table "BY STATE BY GROUP — 04 Homeowners Multiple Peril", Illinois. Parsed deterministically and validated (ranks 1..N, cumulative share = running sum); on any failure nothing is written for that line. A refresh replaces the whole line, so a group that leaves the top 10 disappears.
- **Renters:** NAIC reports tenant (HO-4) policies *inside* homeowners multiple peril and no official source publishes a separate renters ranking, so the renters line is **not written**. `get_insurance_providers(line="renters")` returns `{error: {code: "not_found"}}` (HTTP 404) with that explanation.
- **Row shape in `providers`:** the table columns minus `line`/`expires_at`, plus `expired: bool` (past `expires_at`). `products` values are only ever `true` (with evidence) or `null` = "not stated on the insurer's own site", never `false`. `writes_new_policies_il` is `"no"` only on an explicit insurer statement; otherwise `"unknown"`.
- **`sources` items:** `{title, url, trust_level, field?, quote?}`: `field` names the value the source supports (e.g. `market_share_pct`, `products.renters`) and `quote` is the text it was read from. Product evidence comes only from the insurer's main site (apex or `www.` host; not agent, affinity or campaign subdomains), never from educational/blog pages or another state's page; query strings are stripped.
- **Complaint index:** NAIC computes it per *company* in its Consumer Insurance Search app, while this directory is per *group*; attaching one company's index to a group would misrepresent it, so it stays `null` until a group-level official figure is available. **Average premium:** no official per-insurer figure exists, so it is always `null`.
- **`official_site_url`:** the group's homepage from a curated registry keyed by NAIC group code (`null` if a group is not in the registry). No affiliate, quote-funnel or tracking links.
- DDL as created by the pipeline adds `not null` on `line`, `rank_by_market_share`, `insurer_name`, `market_share_source_url`, `writes_new_policies_il` (default `'unknown'`), `products`/`sources` (defaults `{}`/`[]`) and `retrieved_at`. TTL 35 days (monthly refresh).
- Panel: the agent emits `panel {type: "insurance_providers", data: <InsuranceProvidersResult>}`.

## 7. Resident data controls (architecture §15.7)

- `DELETE /v1/me` (cookie `zeus_rid`) → `204`. Permanently deletes this Resident's row and, by cascade, their conversations, messages, citations, feedback and wrong-answer reports, then clears the cookie. It is idempotent: an unknown Resident also gets `204`. An `audit_log`-style entry records `{resident_hash, deleted_at}` with no content.
- **Traces and live turn streams (2026-12-12).** Before the cascade, the API collects the `trace_id`s of the Resident's messages. After it, best effort and never blocking the `204`: it deletes the Resident's live turn event streams (`zeus:turn:{turn_id}:events`, found through `zeus:rid:{rid}:turns`, a set the API keeps for 1 h, the streams' own TTL) and queues a content-free job `{trace_ids, turn_ids, attempt}` on the Redis stream `zeus:deletions` (group `agent-workers`). The agent-worker, which holds the Langfuse keys (the API has none), deletes the streams again and the traces through the Langfuse public API (`DELETE /api/public/traces` with `traceIds`, batches of 100), retrying up to 5 times with backoff; a job left pending by a dead worker is reclaimed after 15 min and run again (idempotent). Langfuse deletes traces asynchronously; if Langfuse is off in the worker the job is logged and dropped.
- The frontend proxy allowlists `DELETE v1/me`. The UI offers "Delete my data" on the "How Zeus works" (/about) page, behind a confirmation step.
