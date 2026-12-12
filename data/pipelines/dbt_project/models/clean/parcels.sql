{{ config(post_hook=[
    create_index(['pin14'], unique=true),
    create_index(['pin10']),
    create_index(['normalized_address']),
]) }}

-- One row per Parcel (pin14) in the City triad for the latest assessor year, with the
-- parcel's property address, Taxpayer of Record and residential characteristics.
with universe as (
    {{ latest_per_key(source('raw', 'cc_parcel_universe'), 'pin') }}
),

addresses as (
    {{ latest_per_key(source('raw', 'cc_parcel_addresses'), 'pin') }}
),

chars_src as (
    {{ latest_per_key(source('raw', 'cc_res_characteristics'), 'row_id') }}
),

-- Multi-card parcels (several improvements on one PIN) are rolled up to the PIN.
chars as (
    select
        pin,
        min(nullif({{ to_int('char_yrblt') }}, 0)) as year_built,
        sum({{ to_int('char_bldg_sf') }}) as bldg_sf,
        max({{ to_int('char_land_sf') }}) as land_sf,
        sum({{ to_int('char_beds') }}) as beds,
        sum(case upper(btrim(char_apts))
                when 'TWO' then 2 when 'THREE' then 3 when 'FOUR' then 4
                when 'FIVE' then 5 when 'SIX' then 6 when 'NONE' then 0
                else {{ to_int('char_apts') }} end) as apts
    from chars_src
    group by pin
)

select
    u.pin as pin14,
    coalesce(nullif(u.pin10, ''), left(u.pin, 10)) as pin10,
    nullif(btrim(u.class), '') as property_class,
    nullif(btrim(u.township_name), '') as township_name,
    nullif(btrim(u.nbhd_code), '') as nbhd_code,
    nullif(btrim(u.census_tract_geoid), '') as census_tract,
    {{ to_int('u.year') }} as assessor_year,
    {{ point_geom('u.lat', 'u.lon') }} as geom,
    nullif(btrim(a.prop_address_full), '') as prop_address_full,
    clean.normalize_address(a.prop_address_full) as normalized_address,
    clean.parse_address(a.prop_address_full) as address_parts,
    coalesce(nullif(btrim(a.prop_address_zipcode_1), ''), nullif(btrim(u.zip_code), '')) as zip,
    -- Taxpayer of Record = the name on the tax bill mailing address. NOT the owner.
    nullif(btrim(a.mail_address_name), '') as taxpayer_of_record,
    c.year_built,
    c.bldg_sf,
    c.land_sf,
    c.beds,
    c.apts,
    '{{ "nj4t-kc8j" }}'::text as _source_dataset,
    u.row_id::text as _source_record_id,
    greatest(u._ingested_at, a._ingested_at)::timestamptz as _ingested_at
from universe u
left join addresses a on a.pin = u.pin
left join chars c on c.pin = u.pin
where u.pin ~ '^\d{14}$'
