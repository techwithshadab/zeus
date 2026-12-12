{%- set deps = [
    'chi_community_areas', 'cc_parcel_universe', 'chi_building_violations',
    'chi_building_permits', 'chi_311', 'chi_affordable_rental'
] -%}

-- One row per Community Area. No crime data, rankings or demographics here (D3).
-- 311 figures use the same window as the building dossier (12 months ending 30 days ago).
with ca as (
    select community_area_number, community_area_name from {{ ref('community_areas') }}
),

bld as (
    select community_area_number, count(*) as buildings_count
    from {{ ref('buildings') }}
    where community_area_number is not null
    group by community_area_number
),

viol as (
    select community_area_number, count(distinct violation_id) as violations_open
    from {{ ref('building_violations') }}
    where violation_status = 'OPEN' and community_area_number is not null
    group by community_area_number
),

newc as (
    select community_area_number, count(distinct permit_id) as permits_new_construction_12m
    from {{ ref('building_permits') }}
    where permit_type = 'PERMIT - NEW CONSTRUCTION'
      and issue_date >= ({{ chicago_now() }} - interval '12 months')::date
      and community_area_number is not null
    group by community_area_number
),

sr as (
    select community_area_number, sr_type, count(*) as n
    from {{ ref('service_requests_311') }}
    where community_area_number is not null
      and sr_type is not null
      and not is_duplicate
      and created_at >= {{ sr311_window_start() }}
      and created_at < {{ sr311_window_end() }}
    group by community_area_number, sr_type
),

sr_ranked as (
    select *, row_number() over (partition by community_area_number order by n desc, sr_type) as rn
    from sr
    where n >= 3
),

sr_top as (
    select
        community_area_number,
        jsonb_agg(jsonb_build_object('sr_type', sr_type, 'count', n) order by n desc, sr_type) as top_types
    from sr_ranked
    where rn <= 10
    group by community_area_number
),

wib as (
    select community_area_number, sum(n) as water_in_basement
    from sr
    where sr_type = 'Water in Basement Complaint'
    group by community_area_number
),

aff as (
    select community_area_number, count(*) as developments, sum(coalesce(units, 0)) as units
    from {{ ref('affordable_rental') }}
    where community_area_number is not null
    group by community_area_number
)

select
    ca.community_area_number::int as community_area_number,
    ca.community_area_name::text as community_area_name,
    coalesce(bld.buildings_count, 0)::int as buildings_count,
    (case when coalesce(bld.buildings_count, 0) > 0
          then round(100.0 * coalesce(viol.violations_open, 0) / bld.buildings_count, 2) end)::float8
        as violations_open_per_100_buildings,
    coalesce(newc.permits_new_construction_12m, 0)::int as permits_new_construction_12m,
    coalesce(sr_top.top_types, '[]'::jsonb)::jsonb as sr311_12m_top_types,
    coalesce(wib.water_in_basement, 0)::int as sr311_water_in_basement_12m,
    coalesce(aff.developments, 0)::int as affordable_developments,
    coalesce(aff.units, 0)::int as affordable_units,
    ('311 request volume reflects how often residents report problems, not only how many '
     || 'problems exist; areas differ in reporting habits.')::text as reporting_caveat,
    {{ source_freshness(deps) }}::jsonb as source_freshness,
    {{ data_as_of(deps) }}::timestamptz as data_as_of
from ca
left join bld on bld.community_area_number = ca.community_area_number
left join viol on viol.community_area_number = ca.community_area_number
left join newc on newc.community_area_number = ca.community_area_number
left join sr_top on sr_top.community_area_number = ca.community_area_number
left join wib on wib.community_area_number = ca.community_area_number
left join aff on aff.community_area_number = ca.community_area_number
