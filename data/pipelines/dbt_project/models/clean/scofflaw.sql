-- Building Code Scofflaw List (crg5-4zyp). Defendant names are not ingested.
with src as (
    {{ latest_per_key(source('raw', 'chi_scofflaw'), 'record_id') }}
),

typed as (
    select
        record_id,
        nullif(btrim(address), '') as address,
        nullif(btrim(secondary_address), '') as secondary_address,
        nullif(btrim(circuit_court_case_number), '') as circuit_court_case_number,
        {{ to_date('building_list_date') }} as building_list_date,
        {{ to_date('owner_list_date') }} as owner_list_date,
        clean.normalize_address(address) as normalized_address,
        {{ point_geom('latitude', 'longitude') }} as geom,
        {{ provenance('crg5-4zyp', 'record_id') }}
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
