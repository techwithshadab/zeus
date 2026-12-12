{{ config(post_hook=[
    create_index(['building_id']),
    create_index(['community_area_number']),
]) }}

-- Building Permits (ydr8-5enu). Contact names are not ingested (personal data).
-- `pin_list` (when present) links by PIN first. _source_record_id = `id`.
with src as (
    {{ latest_per_key(source('raw', 'chi_building_permits'), 'id') }}
),

typed as (
    select
        id as permit_id,
        nullif(btrim(permit), '') as permit_number,
        nullif(btrim(permit_type), '') as permit_type,
        nullif(btrim(permit_status), '') as permit_status,
        nullif(btrim(permit_milestone), '') as permit_milestone,
        nullif(btrim(review_type), '') as review_type,
        nullif(btrim(work_type), '') as work_type,
        nullif(btrim(work_description), '') as work_description,
        {{ to_date('application_start_date') }} as application_start_date,
        {{ to_date('issue_date') }} as issue_date,
        {{ to_num('reported_cost') }} as reported_cost,
        {{ to_num('total_fee') }} as total_fee,
        {{ to_int('residential_unit_change') }} as residential_unit_change,
        {{ pin10_from("split_part(pin_list, '|', 1)") }} as pin10_hint,
        nullif(concat_ws(' ', street_number, street_direction, street_name), '') as address,
        clean.normalize_address(concat_ws(' ', street_number, street_direction, street_name)) as normalized_address,
        {{ point_geom('latitude', 'longitude') }} as geom,
        {{ provenance('ydr8-5enu', 'id') }}
    from src
),

linked as (
    {{ link_buildings('typed', pin_column='pin10_hint') }}
)

select
    l.*,
    st_y(l.geom) as lat,
    st_x(l.geom) as lon,
    adm_w.ward,
    adm_ca.community_area_number
from linked l
{{ admin_area_joins('l.geom') }}
