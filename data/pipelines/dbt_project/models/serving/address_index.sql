{{ config(post_hook=[
    create_index(['normalized_address gin_trgm_ops'], 'gin'),
    create_index(['geom'], 'gist'),
    create_index(['building_id']),
    create_index(['pin14']),
]) }}

-- One row per Address inside Chicago (rows outside every Community Area are dropped).
select
    a.address_id::text as address_id,
    a.normalized_address::text as normalized_address,
    a.street_number::text as street_number,
    a.street_dir::text as street_dir,
    a.street_name::text as street_name,
    a.street_type::text as street_type,
    a.unit::text as unit,
    a.zip::text as zip,
    a.lat::float8 as lat,
    a.lon::float8 as lon,
    a.geom::geometry(Point, 4326) as geom,
    a.building_id::text as building_id,
    a.pin14::text as pin14,
    a.ward::int as ward,
    a.community_area_number::int as community_area_number,
    ca.community_area_name::text as community_area_name,
    a.census_tract::text as census_tract,
    a.match_confidence::float8 as match_confidence,
    {{ data_as_of(['cc_address_points', 'cc_parcel_addresses', 'cc_parcel_universe', 'chi_community_areas', 'chi_wards_2023']) }}::timestamptz as data_as_of
from {{ ref('addresses') }} a
join {{ ref('community_areas') }} ca on ca.community_area_number = a.community_area_number
where a.normalized_address is not null
