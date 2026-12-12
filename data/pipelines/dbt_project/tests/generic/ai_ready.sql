{#- AI-Ready gates (architecture §6). A failing gate fails `dbt build`. -#}

{#- Every serving row says how current it is. -#}
{% test data_as_of_present(model, max_age_hours=none) %}
select *
from {{ model }}
where data_as_of is null
{% if max_age_hours %}
   or data_as_of < now() - interval '{{ max_age_hours }} hours'
{% endif %}
{% endtest %}

{#- Geometry lies inside Chicago (within `tolerance_deg` ≈ 100 m of a Community Area). -#}
{% test within_chicago(model, column_name, tolerance_deg=0.001) %}
select m.*
from {{ model }} m
where m.{{ column_name }} is not null
  and not exists (
      select 1 from {{ ref('community_areas_subdivided') }} c
      where st_dwithin(c.geom, m.{{ column_name }}, {{ tolerance_deg }})
  )
{% endtest %}

{#- lat/lon columns inside the Chicago bounding box. -#}
{% test lat_lon_in_chicago(model, lat='lat', lon='lon') %}
select *
from {{ model }}
where ({{ lat }} is not null or {{ lon }} is not null)
  and not ({{ lat }} between 41.64 and 42.03 and {{ lon }} between -87.95 and -87.52)
{% endtest %}

{% test expression_is_true(model, expression, column_name=none) %}
select * from {{ model }} where not ({{ expression }})
{% endtest %}

{% test unique_combination_of_columns(model, combination_of_columns) %}
select {{ combination_of_columns | join(', ') }}, count(*) as n
from {{ model }}
group by {{ combination_of_columns | join(', ') }}
having count(*) > 1
{% endtest %}

{#- A table is never silently empty. -#}
{% test not_empty(model, min_rows=1, column_name=none) %}
select 1 where (select count(*) from {{ model }}) < {{ min_rows }}
{% endtest %}
