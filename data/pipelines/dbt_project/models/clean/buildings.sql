{{ config(post_hook=[
    create_index(['building_id'], unique=true),
    create_index(['geom'], 'gist'),
]) }}

-- Building = pin10 (docs/contracts.md §1). Condo units share their building's pin10.
-- Known v1 limitation: several structures on one land parcel collapse into one Building.
with p as (
    select * from {{ ref('parcels') }}
),

agg as (
    select
        pin10 as building_id,
        pin10,
        count(*) as parcel_count,
        st_centroid(st_collect(geom)) as geom,
        mode() within group (order by property_class) as building_class,
        min(year_built) as year_built,
        sum(apts) filter (where apts > 0) as apts_total,
        count(*) filter (where property_class = '299') as condo_units,
        mode() within group (order by normalized_address) as primary_address,
        array_agg(distinct normalized_address order by normalized_address)
            filter (where normalized_address is not null) as addresses,
        mode() within group (order by census_tract) as census_tract,
        count(distinct taxpayer_of_record) as taxpayer_names,
        min(taxpayer_of_record) as any_taxpayer,
        max(_ingested_at) as _ingested_at,
        min(_source_record_id) as _source_record_id
    from p
    group by pin10
)

select
    a.building_id,
    a.pin10,
    a.parcel_count::int as parcel_count,
    a.geom,
    st_y(a.geom) as lat,
    st_x(a.geom) as lon,
    a.building_class,
    a.year_built,
    coalesce(a.apts_total, case when a.condo_units > 0 then a.condo_units end)::int as num_units,
    a.primary_address,
    coalesce(a.addresses, array[]::text[]) as addresses,
    a.census_tract,
    -- Only expose a Taxpayer of Record when the whole Building has exactly one
    -- (condo buildings have one per unit; those are private individuals).
    case when a.taxpayer_names = 1 then a.any_taxpayer end as taxpayer_of_record,
    adm_w.ward,
    adm_ca.community_area_number,
    'nj4t-kc8j'::text as _source_dataset,
    a._source_record_id,
    a._ingested_at
from agg a
{{ admin_area_joins('a.geom') }}
