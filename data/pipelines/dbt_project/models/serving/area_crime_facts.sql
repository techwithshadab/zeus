-- Crime counts by Community Area, year and category: last 5 full years plus year to date.
-- Shown only when a resident explicitly asks (D3); never ranked or compared.
--
-- Category mapping from CPD primary_type (macros/crime_category.sql):
--   violent  = HOMICIDE, CRIMINAL SEXUAL ASSAULT, ROBBERY, ASSAULT, BATTERY, KIDNAPPING,
--              HUMAN TRAFFICKING (simple and aggravated assault/battery both count)
--   property = BURGLARY, THEFT, MOTOR VEHICLE THEFT, ARSON, CRIMINAL DAMAGE
--   other    = every other primary_type
-- Incidents without coordinates have no spatially derived Community Area and are not counted.
with years as (
    select generate_series(
        extract(year from {{ chicago_now() }})::int - 5,
        extract(year from {{ chicago_now() }})::int
    ) as year
),

grid as (
    select ca.community_area_number, y.year, c.category
    from {{ ref('community_areas') }} ca
    cross join years y
    cross join (values ('violent'), ('property'), ('other')) as c (category)
),

counts as (
    select community_area_number, year, category, count(*) as incidents
    from {{ ref('crimes') }}
    where community_area_number is not null
      and occurred_at <= {{ chicago_now() }}
    group by community_area_number, year, category
)

select
    g.community_area_number::int as community_area_number,
    g.year::int as year,
    g.category::text as category,
    coalesce(c.incidents, 0)::int as incidents,
    {{ data_as_of(['chi_crimes', 'chi_community_areas']) }}::timestamptz as data_as_of
from grid g
left join counts c using (community_area_number, year, category)
