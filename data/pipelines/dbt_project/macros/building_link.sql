{#-
  Building linkage for City records (docs/contracts.md §1).

  Input: a relation/CTE with columns `normalized_address`, `geom` (Point 4326) and,
  when `pin_column` is given, a 10-digit PIN hint in that column.

  Order of precedence, each stored as match_method / match_confidence:
    1. pin      — the record carries a PIN whose pin10 is a known Building     -> 1.0
    2. address  — normalized address equals a known address (clean.address_lookup)
                  -> 0.95 when the address maps to one Building, 0.6 when ambiguous
    3. spatial  — nearest Cook County address point within 25 m of the record's
                  coordinates -> 0.8 at 0 m falling linearly to 0.4 at 25 m
  Records matching none get building_id = null.

  The spatial lookup sits in a LATERAL whose gating condition only references the
  outer row, so PostgreSQL skips the KNN search for rows already matched.
-#}
{% macro link_buildings(relation, pin_column=none) %}
select
    r.*,
    coalesce({% if pin_column %}pin_b.building_id, {% endif %}addr.building_id, sp.building_id) as building_id,
    case
        {% if pin_column %}when pin_b.building_id is not null then 'pin'{% endif %}
        when addr.building_id is not null then 'address'
        when sp.building_id is not null then 'spatial'
    end as match_method,
    case
        {% if pin_column %}when pin_b.building_id is not null then 1.0::float8{% endif %}
        when addr.building_id is not null then addr.match_confidence
        when sp.building_id is not null
            then round((0.8 - 0.4 * least(sp.distance_m, 25.0) / 25.0)::numeric, 3)::float8
    end as match_confidence
from {{ relation }} r
{% if pin_column %}
left join {{ ref('buildings') }} pin_b on pin_b.building_id = r.{{ pin_column }}
{% endif %}
left join {{ ref('address_lookup') }} addr on addr.normalized_address = r.normalized_address
left join lateral (
    select ap.building_id,
           st_distance(ap.geom_3435, st_transform(r.geom, 3435)) * 0.3048 as distance_m
    from {{ ref('address_points') }} ap
    where addr.building_id is null
      {% if pin_column %}and pin_b.building_id is null{% endif %}
      and r.geom is not null
      and ap.building_id is not null
      and st_dwithin(ap.geom_3435, st_transform(r.geom, 3435), 82.021)  -- 25 m in US feet
    order by ap.geom_3435 <-> st_transform(r.geom, 3435)
    limit 1
) sp on true
{% endmacro %}
