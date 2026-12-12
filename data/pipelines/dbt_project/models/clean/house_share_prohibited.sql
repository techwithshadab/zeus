-- House Share Prohibited Buildings List (7bzs-jsyj). Links by PIN first (the list carries
-- a PIN or PIN range; its first 10 digits are the Building). Association names not ingested.
with src as (
    {{ latest_per_key(source('raw', 'chi_house_share_prohibited'), 'application_id') }}
),

typed as (
    select
        application_id,
        nullif(concat_ws(' ', address_number, street_direction, street_name, street_type), '') as address,
        -- "1101, 1111, 1133-1155" -> first number
        clean.normalize_address(
            concat_ws(' ', split_part(address_number, ',', 1), street_direction, street_name, street_type)
        ) as normalized_address,
        {{ to_int('number_of_units') }} as number_of_units,
        {{ pin10_from('pin') }} as pin10_hint,
        {{ to_date('vote_date') }} as vote_date,
        {{ to_date('recorded_date') }} as recorded_date,
        {{ point_geom('latitude', 'longitude') }} as geom,
        {{ provenance('7bzs-jsyj', 'application_id') }}
    from src
),

linked as (
    {{ link_buildings('typed', pin_column='pin10_hint') }}
)

select
    l.*,
    adm_w.ward,
    adm_ca.community_area_number
from linked l
{{ admin_area_joins('l.geom') }}
