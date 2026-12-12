-- Affordable Rental Housing Developments (s6ha-ppgi). No natural id: `:id` is the record id.
with src as (
    {{ latest_per_key(source('raw', 'chi_affordable_rental'), '_socrata_id') }}
),

typed as (
    select
        _socrata_id,
        nullif(btrim(property_name), '') as property_name,
        nullif(btrim(property_type), '') as property_type,
        nullif(btrim(management_company), '') as management_company,
        nullif(btrim(address), '') as address,
        nullif(btrim(zip_code), '') as zip,
        {{ to_int('units') }} as units,
        clean.normalize_address(address) as normalized_address,
        {{ point_geom('latitude', 'longitude') }} as geom,
        {{ provenance('s6ha-ppgi', '_socrata_id') }}
    from src
),

linked as (
    {{ link_buildings('typed') }}
)

select
    l.*,
    adm_w.ward,
    adm_ca.community_area_number
from linked l
{{ admin_area_joins('l.geom') }}
