{{ config(post_hook=[
    create_index(['address_id'], unique=true),
    create_index(['normalized_address']),
]) }}

-- Every searchable Address: Cook County address points, plus Assessor parcel addresses
-- not already covered by an address point (condo units, parcels without a point).
-- Each row is linked to a Parcel / Building with a confidence score:
--   1.00  address point whose PIN is a known City parcel, or the Assessor's own parcel address
--   0.90  address point whose PIN's pin10 is a known Building (pin14 not in this year's roll)
--   0.80  address point linked by normalized-address match to a parcel address (one Building)
--   0.50  same, but the address maps to several Buildings (most common chosen)
--   0.00  no Building found
with addr_to_building as (
    select
        normalized_address,
        mode() within group (order by pin10) as building_id,
        count(distinct pin10) as n_buildings
    from {{ ref('parcels') }}
    where normalized_address is not null
    group by normalized_address
),

ap as (
    select
        ap.address_id,
        ap.normalized_address,
        ap.street_number,
        ap.street_dir,
        ap.street_name,
        ap.street_type,
        ap.unit,
        ap.zip,
        ap.geom,
        coalesce(ap.building_id, ab.building_id) as building_id,
        ap.parcel_pin14 as pin14,
        case
            when ap.parcel_pin14 is not null then 1.0
            when ap.building_id is not null then 0.9
            when ab.n_buildings = 1 then 0.8
            when ab.n_buildings > 1 then 0.5
            else 0.0
        end::float8 as match_confidence,
        ap._source_dataset,
        ap._source_record_id,
        ap._ingested_at
    from {{ ref('address_points') }} ap
    left join addr_to_building ab
        on ap.building_id is null and ab.normalized_address = ap.normalized_address
),

pa as (
    select
        'pa-' || p.pin14 as address_id,
        p.normalized_address,
        p.address_parts[1] as street_number,
        p.address_parts[2] as street_dir,
        p.address_parts[3] as street_name,
        p.address_parts[4] as street_type,
        p.address_parts[5] as unit,
        p.zip,
        p.geom,
        p.pin10 as building_id,
        p.pin14,
        1.0::float8 as match_confidence,
        'nj4t-kc8j'::text as _source_dataset,
        p._source_record_id,
        p._ingested_at
    from {{ ref('parcels') }} p
    where p.normalized_address is not null
      and p.geom is not null
      and p.address_parts[1] is not null
      and (
          p.address_parts[5] is not null
          or not exists (
              select 1 from {{ ref('address_points') }} x
              where x.normalized_address = p.normalized_address
                and x.building_id is not distinct from p.pin10
          )
      )
),

unioned as (
    select * from ap
    union all
    select * from pa
)

select
    u.address_id,
    u.normalized_address,
    u.street_number,
    u.street_dir,
    u.street_name,
    u.street_type,
    u.unit,
    u.zip,
    st_y(u.geom) as lat,
    st_x(u.geom) as lon,
    u.geom,
    u.building_id,
    u.pin14,
    b.census_tract,
    u.match_confidence,
    adm_w.ward,
    adm_ca.community_area_number,
    u._source_dataset,
    u._source_record_id,
    u._ingested_at
from unioned u
left join {{ ref('buildings') }} b on b.building_id = u.building_id
{{ admin_area_joins('u.geom') }}
