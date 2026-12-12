-- Fixture for zeus-data tests: the contracts §2 serving tables (exact columns) with a
-- handful of FAKE rows. Street names, PINs and taxpayer names are invented.
-- Requires extensions postgis + pg_trgm (created by the test fixture).

create schema if not exists serving;

create table serving.address_index (
    address_id text primary key,
    normalized_address text,
    street_number text,
    street_dir text,
    street_name text,
    street_type text,
    unit text null,
    zip text,
    lat float8,
    lon float8,
    geom geometry(Point, 4326),
    building_id text null,
    pin14 text null,
    ward int,
    community_area_number int,
    community_area_name text,
    census_tract text null,
    match_confidence float8,
    data_as_of timestamptz
);
create index address_index_trgm on serving.address_index using gin (normalized_address gin_trgm_ops);
create index address_index_geom on serving.address_index using gist (geom);

create table serving.building_dossier (
    building_id text primary key,
    pin10 text,
    primary_address text,
    addresses text[],
    lat float8,
    lon float8,
    ward int,
    community_area_number int,
    community_area_name text,
    year_built int null,
    building_class text null,
    num_units int null,
    parcel_count int,
    violations_total int,
    violations_open int,
    violations_last_5y int,
    last_violation_date date null,
    open_violations jsonb,
    permits_last_10y int,
    last_permit_date date null,
    recent_permits jsonb,
    is_scofflaw bool,
    scofflaw_list_date date null,
    vacant_violations int,
    house_share_prohibited bool,
    sr311_12m_by_type jsonb,
    taxpayer_of_record text null,
    source_freshness jsonb,
    data_as_of timestamptz
);

create table serving.parcel_summary (
    pin14 text primary key,
    building_id text,
    property_class text,
    township_name text,
    year_built int null,
    bldg_sf int null,
    land_sf int null,
    beds int null,
    apts int null,
    taxpayer_of_record text null,
    assessor_year int,
    data_as_of timestamptz
);

create table serving.area_profile (
    community_area_number int primary key,
    community_area_name text,
    buildings_count int,
    violations_open_per_100_buildings float8,
    permits_new_construction_12m int,
    sr311_12m_top_types jsonb,
    sr311_water_in_basement_12m int,
    affordable_developments int,
    affordable_units int,
    reporting_caveat text,
    source_freshness jsonb,
    data_as_of timestamptz
);

create table serving.area_crime_facts (
    community_area_number int,
    year int,
    category text check (category in ('violent', 'property', 'other')),
    incidents int,
    data_as_of timestamptz,
    primary key (community_area_number, year, category)
);

create table serving.citywide_summary (
    metric text primary key,
    value float8,
    unit text,
    data_as_of timestamptz
);

create table serving.dataset_health (
    dataset_key text primary key,
    dataset_id text,
    portal text,
    last_ingested_at timestamptz,
    source_rows_updated_at timestamptz null,
    row_count bigint,
    freshness_sla_hours int,
    status text check (status in ('fresh', 'stale', 'degraded')),
    data_as_of timestamptz
);

-- ------------------------------------------------------------------ rows

insert into serving.address_index
    (address_id, normalized_address, street_number, street_dir, street_name, street_type, unit,
     zip, lat, lon, geom, building_id, pin14, ward, community_area_number, community_area_name,
     census_tract, match_confidence, data_as_of)
values
    -- Building 1701100001 (West Town): an address range, two addresses
    ('A-0001', '1234 N EXAMPLE AVE', '1234', 'N', 'EXAMPLE', 'AVE', null, '60622',
     41.90350, -87.67210, st_setsrid(st_makepoint(-87.67210, 41.90350), 4326),
     '1701100001', '17011000010000', 1, 24, 'WEST TOWN', '17031242000', 0.98, now()),
    ('A-0002', '1236 N EXAMPLE AVE', '1236', 'N', 'EXAMPLE', 'AVE', null, '60622',
     41.90358, -87.67210, st_setsrid(st_makepoint(-87.67210, 41.90358), 4326),
     '1701100001', '17011000010000', 1, 24, 'WEST TOWN', '17031242000', 0.98, now()),
    -- Building 1432200002 (Lincoln Park): condo, two unit PINs
    ('A-0003', '500 W SAMPLE ST', '500', 'W', 'SAMPLE', 'ST', null, '60614',
     41.92100, -87.64200, st_setsrid(st_makepoint(-87.64200, 41.92100), 4326),
     '1432200002', '14322000021001', 43, 7, 'LINCOLN PARK', '17031070300', 0.95, now()),
    -- Two different buildings sharing number + street name on opposite sides of Madison
    ('A-0004', '2200 N TESTING BLVD', '2200', 'N', 'TESTING', 'BLVD', null, '60647',
     41.92200, -87.70000, st_setsrid(st_makepoint(-87.70000, 41.92200), 4326),
     '1336600003', '13366000030000', 32, 22, 'LOGAN SQUARE', null, 0.9, now()),
    ('A-0005', '2200 S TESTING BLVD', '2200', 'S', 'TESTING', 'BLVD', null, '60623',
     41.85200, -87.70000, st_setsrid(st_makepoint(-87.70000, 41.85200), 4326),
     '1626600004', '16266000040000', 24, 30, 'SOUTH LAWNDALE', null, 0.9, now());

insert into serving.building_dossier values
    ('1701100001', '1701100001', '1234 N EXAMPLE AVE',
     array['1234 N EXAMPLE AVE', '1236 N EXAMPLE AVE'], 41.90354, -87.67210, 1, 24, 'WEST TOWN',
     1908, '2-11', 6, 1,
     14, 2, 5, '2026-09-14',
     '[{"violation_code": "CN190019", "description": "ARRANGE PREMISE INSPECTION", "status": "OPEN", "violation_date": "2026-09-14", "source_record_id": "6100001"},
       {"violation_code": "CN104015", "description": "REPAIR PORCH STAIRS", "status": "OPEN", "violation_date": "2026-03-02", "source_record_id": "6100002"}]',
     3, '2025-05-20',
     '[{"permit_number": "100900001", "permit_type": "PERMIT - RENOVATION/ALTERATION", "work_description": "REPLACE REAR PORCH", "issue_date": "2025-05-20", "source_record_id": "3200001"}]',
     false, null, 0, false,
     '{"Building Violation": 4, "Rodent Baiting/Rat Complaint": 3, "No Heat": 5}',
     'EXAMPLE PROPERTY HOLDINGS LLC',
     '{"chi_building_violations": "2026-12-11T06:00:00+00:00", "chi_311": "2026-12-11T06:00:00+00:00"}',
     now()),
    ('1432200002', '1432200002', '500 W SAMPLE ST', array['500 W SAMPLE ST'],
     41.92100, -87.64200, 43, 7, 'LINCOLN PARK',
     1925, '2-99', 12, 12,
     2, 0, 0, '2016-01-10', '[]',
     1, '2024-02-01', '[]',
     false, null, 0, false,
     -- a mis-produced pipeline row: the count of 2 must never be shown
     '{"Water in Basement": 2, "Street Light Out": 7}',
     'SAMPLE CONDOMINIUM ASSN',
     '{}', now()),
    ('1336600003', '1336600003', '2200 N TESTING BLVD', array['2200 N TESTING BLVD'],
     41.92200, -87.70000, 32, 22, 'LOGAN SQUARE', null, null, null, 1,
     0, 0, 0, null, '[]', 0, null, '[]', false, null, 0, false, '{}', null, '{}', now()),
    ('1626600004', '1626600004', '2200 S TESTING BLVD', array['2200 S TESTING BLVD'],
     41.85200, -87.70000, 24, 30, 'SOUTH LAWNDALE', null, null, null, 1,
     0, 0, 0, null, '[]', 0, null, '[]', true, '2025-01-15', 1, false, '{}',
     -- an (invented) private individual: the name must be withheld by zeus-data
     'JOHN Q EXAMPLE', '{}', now());

insert into serving.parcel_summary values
    ('17011000010000', '1701100001', '2-11', 'WEST CHICAGO', 1908, 4200, 3125, 9, 6,
     'EXAMPLE PROPERTY HOLDINGS LLC', 2025, now()),
    ('14322000021001', '1432200002', '2-99', 'NORTH CHICAGO', 1925, 1100, null, 2, null,
     'J Q SAMPLE TRUST', 2025, now());

insert into serving.area_profile values
    (24, 'WEST TOWN', 18000, 3.4, 120,
     '[{"sr_type": "Graffiti Removal Request", "count": 2400}, {"sr_type": "Pothole in Street Complaint", "count": 900}]',
     85, 40, 2100,
     '311 volume reflects reporting habits, not only conditions.',
     '{"chi_311": "2026-12-11T06:00:00+00:00"}', now()),
    (7, 'LINCOLN PARK', 15000, 1.2, 60, '[]', 40, 10, 400, null, '{}', now());

insert into serving.area_crime_facts (community_area_number, year, category, incidents, data_as_of)
select 24, y, c, n, now()
from (values
        (extract(year from now())::int - 1, 'violent', 800),
        (extract(year from now())::int - 1, 'property', 3100),
        (extract(year from now())::int - 1, 'other', 1500),
        (extract(year from now())::int, 'violent', 700),
        (extract(year from now())::int, 'property', 2800),
        (extract(year from now())::int, 'other', 1300)
     ) as v(y, c, n);

insert into serving.citywide_summary values
    ('violations_open_per_100_buildings', 2.7, 'per 100 buildings', now()),
    ('sr311_water_in_basement_12m_per_area_median', 55, 'requests', now()),
    ('unrelated_metric', 1, 'x', now());

insert into serving.dataset_health
    (dataset_key, dataset_id, portal, last_ingested_at, source_rows_updated_at, row_count,
     freshness_sla_hours, status, data_as_of)
values
    ('chi_building_violations', '22u3-xenr', 'data.cityofchicago.org', now() - interval '6 hours', now() - interval '7 hours', 2000000, 48, 'fresh', now()),
    ('chi_building_permits', 'ydr8-5enu', 'data.cityofchicago.org', now() - interval '6 hours', null, 800000, 48, 'fresh', now()),
    ('chi_311', 'v6vf-nfxy', 'data.cityofchicago.org', now() - interval '6 hours', null, 2500000, 48, 'fresh', now()),
    ('chi_crimes', 'ijzp-q8t2', 'data.cityofchicago.org', now() - interval '6 hours', null, 1200000, 48, 'fresh', now()),
    ('chi_wards_2023', 'p293-wvbd', 'data.cityofchicago.org', now() - interval '6 hours', null, 50, 720, 'fresh', now()),
    ('chi_community_areas', 'igwz-8jzy', 'data.cityofchicago.org', now() - interval '6 hours', null, 77, 720, 'fresh', now()),
    ('chi_scofflaw', 'crg5-4zyp', 'data.cityofchicago.org', now() - interval '6 hours', null, 300, 168, 'fresh', now()),
    ('chi_vacant_violations', 'kc9i-wq85', 'data.cityofchicago.org', now() - interval '6 hours', null, 30000, 168, 'fresh', now()),
    ('chi_house_share_prohibited', '7bzs-jsyj', 'data.cityofchicago.org', now() - interval '6 hours', null, 2000, 168, 'fresh', now()),
    ('chi_affordable_rental', 's6ha-ppgi', 'data.cityofchicago.org', now() - interval '6 hours', null, 600, 168, 'fresh', now()),
    ('cc_parcel_universe', 'nj4t-kc8j', 'datacatalog.cookcountyil.gov', now() - interval '6 hours', null, 900000, 720, 'fresh', now()),
    ('cc_parcel_addresses', '3723-97qp', 'datacatalog.cookcountyil.gov', now() - interval '6 hours', null, 900000, 720, 'fresh', now()),
    ('cc_address_points', '78yw-iddh', 'datacatalog.cookcountyil.gov', now() - interval '6 hours', null, 600000, 720, 'fresh', now()),
    ('cc_res_characteristics', 'x54s-btds', 'datacatalog.cookcountyil.gov', now() - interval '6 hours', null, 700000, 720, 'fresh', now());

-- live conditions (contracts §5) — fake values
create table serving.live_conditions (
    scope text not null check (scope in ('community_area', 'zip', 'citywide')),
    scope_key text not null,
    topic text not null,
    headline text not null,
    summary text not null,
    level text not null check (level in ('low', 'moderate', 'high', 'unknown')),
    metric_name text,
    metric_value float8,
    metric_unit text,
    sources jsonb not null default '[]',
    retrieved_at timestamptz not null,
    expires_at timestamptz,
    primary key (scope, scope_key, topic)
);
insert into serving.live_conditions values
 ('citywide','chicago','radon','Radon: test every home','Example citywide radon guidance.','unknown',null,null,null,
  '[{"title":"Example radon guide","url":"https://iema.illinois.gov/example-radon","trust_level":"official"}]', now() - interval '2 days', now() + interval '28 days'),
 ('community_area','1','radon','Radon: some homes test high','Example: about 1 in 4 home tests above the action level.','moderate','share of home tests above 4 pCi/L',24.0,'percent',
  '[{"title":"Example county radon data","url":"https://iema.illinois.gov/example-radon-cook","trust_level":"official"}]', now() - interval '3 days', now() + interval '27 days'),
 ('citywide','chicago','air_quality','Air quality is good','Example AQI reading.','low','AQI',38,'AQI',
  '[{"title":"Example AirNow","url":"https://www.airnow.gov/example","trust_level":"official"}]', now() - interval '2 hours', now() - interval '1 hour'),
 ('citywide','chicago','insurance_costs','Typical renters insurance','Example averages, not quotes.','unknown',null,null,null,
  '[{"title":"Example insurance article","url":"https://example-news.test/insurance","trust_level":"web"}]', now() - interval '10 days', now() + interval '20 days');

create table serving.insurance_providers (
    line text not null check (line in ('homeowners', 'renters')),
    rank_by_market_share int not null,
    insurer_name text not null,
    naic_group_code text,
    market_share_pct float8,
    market_share_year int,
    market_share_source_url text not null,
    writes_new_policies_il text not null default 'unknown'
        check (writes_new_policies_il in ('yes', 'no', 'unknown')),
    products jsonb not null default '{}',
    complaint_index float8,
    complaint_index_year int,
    complaint_source_url text,
    average_premium_usd float8,
    average_premium_source_url text,
    official_site_url text,
    sources jsonb not null default '[]',
    retrieved_at timestamptz not null,
    expires_at timestamptz,
    primary key (line, insurer_name)
);
-- FAKE insurers only. Note: no percent signs in this file (the loader treats them as placeholders).
insert into serving.insurance_providers values
 ('homeowners',2,'Sample Casualty Group','9002',12.5,2025,'https://content.naic.org/example-market-share.pdf','unknown',
  '{"ho3":null,"ho6_condo":null,"renters":null,"sewer_backup_endorsement":null}',null,null,null,null,null,'https://www.sample-casualty.test/',
  '[{"title":"Example NAIC market share report","url":"https://content.naic.org/example-market-share.pdf","trust_level":"official","field":"market_share_pct"}]',
  now() - interval '40 days', now() - interval '5 days'),
 ('homeowners',1,'Example Mutual','9001',30.25,2025,'https://content.naic.org/example-market-share.pdf','unknown',
  '{"ho3":null,"ho6_condo":true,"renters":true,"sewer_backup_endorsement":null}',0.85,2025,'https://content.naic.org/example-complaints',null,null,'https://www.example-mutual.test/',
  '[{"title":"Example NAIC market share report","url":"https://content.naic.org/example-market-share.pdf","trust_level":"official","field":"market_share_pct"},
    {"title":"Insurer site: renters","url":"https://www.example-mutual.test/","trust_level":"vetted","field":"products.renters","quote":"[Renters](https://www.example-mutual.test/renters)"},
    {"title":"Odd source","url":"https://www.example-mutual.test/x","trust_level":"sponsored"}]',
  now() - interval '2 days', now() + interval '33 days');
