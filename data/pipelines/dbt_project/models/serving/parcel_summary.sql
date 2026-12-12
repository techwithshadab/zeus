{{ config(post_hook=[create_index(['building_id'])]) }}

-- One row per Parcel (pin14) of a Building inside Chicago, latest assessor year.
select
    p.pin14::text as pin14,
    p.pin10::text as building_id,
    p.property_class::text as property_class,
    p.township_name::text as township_name,
    p.year_built::int as year_built,
    p.bldg_sf::int as bldg_sf,
    p.land_sf::int as land_sf,
    p.beds::int as beds,
    p.apts::int as apts,
    p.taxpayer_of_record::text as taxpayer_of_record,
    p.assessor_year::int as assessor_year,
    {{ data_as_of(['cc_parcel_universe', 'cc_parcel_addresses', 'cc_res_characteristics']) }}::timestamptz as data_as_of
from {{ ref('parcels') }} p
join {{ ref('buildings') }} b on b.building_id = p.pin10 and b.community_area_number is not null
