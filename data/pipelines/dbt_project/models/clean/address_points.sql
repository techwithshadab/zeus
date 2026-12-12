{{ config(post_hook=[
    create_index(['geom_3435'], 'gist'),
    create_index(['normalized_address']),
]) }}

-- Cook County Address Points (Chicago), one row per address point, normalized and linked
-- to a Parcel (pin14) and Building (pin10) when the point's PIN is a known City parcel.
with src as (
    {{ latest_per_key(source('raw', 'cc_address_points'), 'objectid') }}
),

typed as (
    select
        'ap-' || objectid as address_id,
        objectid,
        clean.parse_address(concat_ws(' ', add_number, st_predir, st_name, st_postyp)) as p,
        clean.canonical_direction(st_posdir) as post_direction,
        nullif(btrim(post_code), '') as zip,
        {{ point_geom('lat', 'long') }} as geom,
        case when regexp_replace(coalesce(pin, ''), '[^0-9]', '', 'g') ~ '^\d{14}$'
             then regexp_replace(pin, '[^0-9]', '', 'g') end as pin14,
        {{ provenance('78yw-iddh', 'objectid') }}
    from src
)

select
    t.address_id,
    t.p[1] as street_number,
    t.p[2] as street_dir,
    t.p[3] as street_name,
    t.p[4] as street_type,
    null::text as unit,
    nullif(concat_ws(' ', t.p[1], t.p[2], t.p[3], t.p[4]), '') as normalized_address,
    t.zip,
    st_y(t.geom) as lat,
    st_x(t.geom) as lon,
    t.geom,
    st_transform(t.geom, 3435) as geom_3435,
    t.pin14,
    case when pr.pin14 is not null then t.pin14 end as parcel_pin14,
    b.building_id,
    t._source_dataset,
    t._source_record_id,
    t._ingested_at
from typed t
left join {{ ref('parcels') }} pr on pr.pin14 = t.pin14
left join {{ ref('buildings') }} b on b.building_id = left(t.pin14, 10)
where t.geom is not null
