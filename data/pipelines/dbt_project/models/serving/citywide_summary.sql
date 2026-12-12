-- Citywide reference values so an area can be put in context without ranking areas.
with ap as (
    select * from {{ ref('area_profile') }}
),

metrics as (
    select 'buildings_count' as metric, sum(buildings_count)::float8 as value, 'buildings' as unit from ap
    union all
    select 'violations_open_per_100_buildings',
           round(100.0 * (select count(distinct violation_id) from {{ ref('building_violations') }}
                          where violation_status = 'OPEN' and community_area_number is not null)
                 / nullif(sum(buildings_count), 0), 2)::float8,
           'open violations per 100 buildings'
    from ap
    union all
    select 'violations_open_per_100_buildings_area_median',
           (percentile_cont(0.5) within group (order by violations_open_per_100_buildings))::float8,
           'open violations per 100 buildings'
    from ap
    union all
    select 'permits_new_construction_12m', sum(permits_new_construction_12m)::float8, 'permits' from ap
    union all
    select 'sr311_water_in_basement_12m', sum(sr311_water_in_basement_12m)::float8, 'requests' from ap
    union all
    select 'sr311_water_in_basement_12m_per_area_median',
           (percentile_cont(0.5) within group (order by sr311_water_in_basement_12m))::float8,
           'requests per community area'
    from ap
    union all
    select 'affordable_developments', sum(affordable_developments)::float8, 'developments' from ap
    union all
    select 'affordable_units', sum(affordable_units)::float8, 'units' from ap
)

select
    metric::text as metric,
    value::float8 as value,
    unit::text as unit,
    (select min(data_as_of) from ap)::timestamptz as data_as_of
from metrics
