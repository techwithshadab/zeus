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
incidents int, data_as_of timestamptz, primary key (community_area_number, year, category)`
Last 5 full years plus year-to-date. The category mapping comes from `primary_type` and is documented in the dbt model.

### `serving.citywide_summary`
`metric text pk, value float8, unit text, data_as_of timestamptz`
(e.g. `violations_open_per_100_buildings`, `sr311_water_in_basement_12m_per_area_median`)

### `serving.dataset_health`
`dataset_key text pk, dataset_id text, portal text, last_ingested_at timestamptz,
source_rows_updated_at timestamptz null, row_count bigint, freshness_sla_hours int,
status text check (status in ('fresh','stale','degraded')), data_as_of timestamptz`
One row for **every** dataset key in §0 (built from the dataset registry, so a dataset that was
never ingested still appears, as `degraded`). `portal` is the portal domain
(e.g. `data.cityofchicago.org`). `fresh` = last successful ingest within `freshness_sla_hours`,
`stale` = within 2× the SLA, `degraded` = older, never ingested, or the latest attempt failed.

Owner: role `zeus_pipelines`. `zeus_mcp` and `zeus_app` get SELECT automatically (default privileges).

### 2.1 Pipeline conventions (slice 1)

- `_source_record_id` (clean) and `source_record_id` (inside `open_violations` / `recent_permits`)
  hold the record id used in record URLs: `id` for violations, permits and crimes; `sr_number`
  for 311; `record_id` (scofflaw), `application_id` (house share), `area_numbe` / `ward`
  (boundaries), `row_id` / `objectid` (Cook County). Vacant-building violations and affordable
  rental developments have no natural id, so they use the Socrata row id (`id_field = ":id"`).
- `address_id` = `ap-<objectid>` (Cook County address point) or `pa-<pin14>` (Assessor parcel
  address not covered by a point, e.g. condo units, which carry `unit`).
- `normalized_address` is produced by `clean.normalize_address(text)` in the warehouse and by
  `zeus_pipelines.addresses.normalize_address` in Python (identical rules; normalize user input
  with it before a trigram lookup).
- `building_dossier.taxpayer_of_record` is null unless all parcels of the Building share one
  Taxpayer of Record (condo unit owners are private individuals); `parcel_summary` has it per PIN.
- All `data_as_of` values = the oldest last-successful-ingest among the datasets the row uses;
  `dataset_health.data_as_of` = when the health row was computed.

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
| `done` | `{outcome: "resolved"\|"escalated"\|"emergency", risk_tier: "T1"\|"T2"\|"T3", message_id, trace_id}` |
| `error` | `{code, message}` |

- `POST /v1/messages/{message_id}/feedback` `{rating: "up"|"down", comment?}` and `POST /v1/messages/{message_id}/report` `{reason}` ("Report a wrong answer").

The frontend must work against a **mock implementation** of all of the above when
`NEXT_PUBLIC_MOCK_API=true`. Fixtures live in `apps/frontend/src/mocks/`.
