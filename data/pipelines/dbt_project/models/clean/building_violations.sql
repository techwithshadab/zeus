{{ config(post_hook=[
    create_index(['building_id']),
    create_index(['community_area_number']),
]) }}

-- Building Violations (22u3-xenr): typed, deduplicated, normalized, spatially joined and
-- linked to a Building. _source_record_id = `id` (record URL: ...json?id=<id>).
with src as (
    {{ latest_per_key(source('raw', 'chi_building_violations'), 'id') }}
),

typed as (
    select
        id as violation_id,
        nullif(btrim(violation_code), '') as violation_code,
        nullif(btrim(violation_description), '') as violation_description,
        nullif(btrim(violation_ordinance), '') as violation_ordinance,
        upper(nullif(btrim(violation_status), '')) as violation_status,
        {{ to_date('violation_date') }} as violation_date,
        {{ to_date('violation_status_date') }} as violation_status_date,
        {{ to_ts('violation_last_modified_date') }} as violation_last_modified_at,
        nullif(btrim(inspection_number), '') as inspection_number,
        nullif(btrim(inspection_status), '') as inspection_status,
        nullif(btrim(inspection_category), '') as inspection_category,
        nullif(btrim(department_bureau), '') as department_bureau,
        nullif(btrim(address), '') as address,
        clean.normalize_address(
            coalesce(
                nullif(concat_ws(' ', street_number, street_direction, street_name, street_type), ''),
                address
            )
        ) as normalized_address,
        {{ point_geom('latitude', 'longitude') }} as geom,
        {{ provenance('22u3-xenr', 'id') }}
    from src
),

linked as (
    {{ link_buildings('typed') }}
)

select
    l.*,
    st_y(l.geom) as lat,
    st_x(l.geom) as lon,
    adm_w.ward,
    adm_ca.community_area_number
from linked l
{{ admin_area_joins('l.geom') }}
