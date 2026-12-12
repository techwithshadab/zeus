{{ config(post_hook=[create_index(['community_area_number', 'year'])]) }}

-- Crimes (ijzp-q8t2): Community Area level only (D3) — no block, no case number, no
-- building link. Community Area comes from the spatial join (rows without coordinates
-- get none and are excluded from serving.area_crime_facts). Category mapping: see
-- macros/crime_category.sql. _source_record_id = `id`.
with src as (
    {{ latest_per_key(source('raw', 'chi_crimes'), 'id') }}
),

typed as (
    select
        id as crime_id,
        {{ to_ts('date') }} as occurred_at,
        nullif(btrim(iucr), '') as iucr,
        upper(nullif(btrim(primary_type), '')) as primary_type,
        nullif(btrim(description), '') as description,
        {{ crime_category('primary_type') }} as category,
        {{ to_bool('arrest') }} as arrest,
        {{ to_bool('domestic') }} as domestic,
        nullif(btrim(fbi_code), '') as fbi_code,
        {{ to_ts('updated_on') }} as source_updated_at,
        {{ point_geom('latitude', 'longitude') }} as geom,
        {{ provenance('ijzp-q8t2', 'id') }}
    from src
)

select
    t.crime_id,
    t.occurred_at,
    extract(year from t.occurred_at)::int as year,
    t.iucr,
    t.primary_type,
    t.description,
    t.category,
    t.arrest,
    t.domestic,
    t.fbi_code,
    t.source_updated_at,
    adm_ca.community_area_number,
    t._source_dataset,
    t._source_record_id,
    t._ingested_at
from typed t
-- Community Area only; the ward join is unused for crimes.
left join lateral (
    select c.community_area_number from {{ ref('community_areas_subdivided') }} c
    where t.geom is not null and st_intersects(c.geom, t.geom) limit 1
) adm_ca on true
