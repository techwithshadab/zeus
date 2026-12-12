{{ config(post_hook=[
    create_index(['pin10']),
    create_index(['community_area_number']),
]) }}

{%- set deps = [
    'cc_parcel_universe', 'cc_parcel_addresses', 'cc_res_characteristics', 'cc_address_points',
    'chi_building_violations', 'chi_building_permits', 'chi_311', 'chi_scofflaw',
    'chi_vacant_violations', 'chi_house_share_prohibited', 'chi_community_areas', 'chi_wards_2023'
] -%}

-- One row per Building (pin10) inside Chicago: assessor facts + City records linked to it.
with b as (
    select * from {{ ref('buildings') }} where community_area_number is not null
),

addr as (
    select building_id, array_agg(distinct normalized_address order by normalized_address) as addresses
    from {{ ref('addresses') }}
    where building_id is not null and normalized_address is not null and unit is null
    group by building_id
),

viol as (
    select
        building_id,
        count(distinct violation_id) as violations_total,
        count(distinct violation_id) filter (where violation_status = 'OPEN') as violations_open,
        count(distinct violation_id) filter (
            where violation_date >= ({{ chicago_now() }} - interval '5 years')::date
        ) as violations_last_5y,
        max(violation_date) as last_violation_date
    from {{ ref('building_violations') }}
    where building_id is not null
    group by building_id
),

open_viol_ranked as (
    select
        building_id, violation_code, violation_description, violation_status, violation_date,
        _source_record_id,
        row_number() over (partition by building_id order by violation_date desc nulls last, violation_id desc) as rn
    from {{ ref('building_violations') }}
    where building_id is not null and violation_status = 'OPEN'
),

open_viol as (
    select
        building_id,
        jsonb_agg(
            jsonb_build_object(
                'violation_code', violation_code,
                'description', violation_description,
                'status', violation_status,
                'violation_date', violation_date,
                'source_record_id', _source_record_id
            )
            order by violation_date desc nulls last, _source_record_id desc
        ) as open_violations
    from open_viol_ranked
    where rn <= 25
    group by building_id
),

perm as (
    select
        building_id,
        count(distinct permit_id) filter (
            where issue_date >= ({{ chicago_now() }} - interval '10 years')::date
        ) as permits_last_10y,
        max(issue_date) as last_permit_date
    from {{ ref('building_permits') }}
    where building_id is not null
    group by building_id
),

recent_perm_ranked as (
    select
        building_id, permit_number, permit_type, work_description, issue_date, _source_record_id,
        row_number() over (partition by building_id order by issue_date desc nulls last, permit_id desc) as rn
    from {{ ref('building_permits') }}
    where building_id is not null and issue_date is not null
),

recent_perm as (
    select
        building_id,
        jsonb_agg(
            jsonb_build_object(
                'permit_number', permit_number,
                'permit_type', permit_type,
                'work_description', work_description,
                'issue_date', issue_date,
                'source_record_id', _source_record_id
            )
            order by issue_date desc, _source_record_id desc
        ) as recent_permits
    from recent_perm_ranked
    where rn <= 15
    group by building_id
),

scof as (
    select building_id, max(building_list_date) as scofflaw_list_date
    from {{ ref('scofflaw') }}
    where building_id is not null
    group by building_id
),

vac as (
    select building_id, count(*) as vacant_violations
    from {{ ref('vacant_building_violations') }}
    where building_id is not null
    group by building_id
),

hs as (
    select distinct building_id
    from {{ ref('house_share_prohibited') }}
    where building_id is not null
),

-- Anti-retaliation rule: 12 months ending 30 days ago; any type with fewer than 3 requests
-- at this Building is omitted so a single request can't be traced back to a resident.
sr_counts as (
    select building_id, sr_type, count(*) as n
    from {{ ref('service_requests_311') }}
    where building_id is not null
      and sr_type is not null
      and not is_duplicate
      and created_at >= {{ sr311_window_start() }}
      and created_at < {{ sr311_window_end() }}
    group by building_id, sr_type
    having count(*) >= 3
),

sr as (
    select building_id, jsonb_object_agg(sr_type, n order by sr_type) as sr311_12m_by_type
    from sr_counts
    group by building_id
)

select
    b.building_id::text as building_id,
    b.pin10::text as pin10,
    coalesce(b.primary_address, a.addresses[1])::text as primary_address,
    coalesce(a.addresses, b.addresses, array[]::text[])::text[] as addresses,
    b.lat::float8 as lat,
    b.lon::float8 as lon,
    b.ward::int as ward,
    b.community_area_number::int as community_area_number,
    ca.community_area_name::text as community_area_name,
    b.year_built::int as year_built,
    b.building_class::text as building_class,
    b.num_units::int as num_units,
    b.parcel_count::int as parcel_count,
    coalesce(v.violations_total, 0)::int as violations_total,
    coalesce(v.violations_open, 0)::int as violations_open,
    coalesce(v.violations_last_5y, 0)::int as violations_last_5y,
    v.last_violation_date::date as last_violation_date,
    coalesce(ov.open_violations, '[]'::jsonb)::jsonb as open_violations,
    coalesce(p.permits_last_10y, 0)::int as permits_last_10y,
    p.last_permit_date::date as last_permit_date,
    coalesce(rp.recent_permits, '[]'::jsonb)::jsonb as recent_permits,
    (s.building_id is not null)::bool as is_scofflaw,
    s.scofflaw_list_date::date as scofflaw_list_date,
    coalesce(vc.vacant_violations, 0)::int as vacant_violations,
    (h.building_id is not null)::bool as house_share_prohibited,
    coalesce(sr.sr311_12m_by_type, '{}'::jsonb)::jsonb as sr311_12m_by_type,
    b.taxpayer_of_record::text as taxpayer_of_record,
    {{ source_freshness(deps) }}::jsonb as source_freshness,
    {{ data_as_of(deps) }}::timestamptz as data_as_of
from b
join {{ ref('community_areas') }} ca on ca.community_area_number = b.community_area_number
left join addr a on a.building_id = b.building_id
left join viol v on v.building_id = b.building_id
left join open_viol ov on ov.building_id = b.building_id
left join perm p on p.building_id = b.building_id
left join recent_perm rp on rp.building_id = b.building_id
left join scof s on s.building_id = b.building_id
left join vac vc on vc.building_id = b.building_id
left join hs h on h.building_id = b.building_id
left join sr on sr.building_id = b.building_id
