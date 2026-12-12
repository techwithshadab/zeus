{{ config(post_hook=[create_index(['normalized_address'], unique=true)]) }}

-- normalized street address -> Building, used to link City records by address.
-- Confidence 0.95 when the address maps to exactly one Building, 0.6 when several do
-- (the Building with the most address rows wins).
with counts as (
    select normalized_address, building_id, count(*) as n
    from {{ ref('addresses') }}
    where normalized_address is not null and building_id is not null
      and street_number is not null
    group by normalized_address, building_id
),

ranked as (
    select
        normalized_address,
        building_id,
        count(*) over (partition by normalized_address) as n_buildings,
        row_number() over (partition by normalized_address order by n desc, building_id) as rn
    from counts
)

select
    normalized_address,
    building_id,
    n_buildings::int as n_buildings,
    (case when n_buildings = 1 then 0.95 else 0.6 end)::float8 as match_confidence
from ranked
where rn = 1
