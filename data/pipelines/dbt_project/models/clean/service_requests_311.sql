{{ config(post_hook=[
    create_index(['building_id']),
    create_index(['community_area_number']),
    create_index(['created_at']),
]) }}

-- 311 Service Requests (v6vf-nfxy), window loaded by monthly partitions.
-- _source_record_id = `sr_number`. Never served per-requester; building-level counts are
-- subject to the anti-retaliation rule in serving.building_dossier.
with src as (
    {{ latest_per_key(source('raw', 'chi_311'), 'sr_number') }}
),

typed as (
    select
        sr_number,
        nullif(btrim(sr_type), '') as sr_type,
        nullif(btrim(sr_short_code), '') as sr_short_code,
        nullif(btrim(owner_department), '') as owner_department,
        nullif(btrim(status), '') as status,
        nullif(btrim(origin), '') as origin,
        {{ to_ts('created_date') }} as created_at,
        {{ to_ts('last_modified_date') }} as last_modified_at,
        {{ to_ts('closed_date') }} as closed_at,
        coalesce({{ to_bool('duplicate') }}, false) as is_duplicate,
        coalesce({{ to_bool('legacy_record') }}, false) as is_legacy,
        nullif(btrim(parent_sr_number), '') as parent_sr_number,
        nullif(btrim(street_address), '') as address,
        nullif(btrim(zip_code), '') as zip,
        clean.normalize_address(
            coalesce(
                nullif(concat_ws(' ', street_number, street_direction, street_name, street_type), ''),
                street_address
            )
        ) as normalized_address,
        {{ point_geom('latitude', 'longitude') }} as geom,
        {{ provenance('v6vf-nfxy', 'sr_number') }}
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
