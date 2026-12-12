{#- Typing helpers: raw is all text (dlt), clean casts defensively. -#}

{% macro to_num(col) -%}
(case when btrim({{ col }}) ~ '^[-+]?[0-9]*\.?[0-9]+([eE][-+]?[0-9]+)?$' then btrim({{ col }})::numeric end)
{%- endmacro %}

{% macro to_int(col) -%}
(case when btrim({{ col }}) ~ '^[-+]?[0-9]*\.?[0-9]+$' and length(btrim({{ col }})) < 15 then round(btrim({{ col }})::numeric)::int end)
{%- endmacro %}

{#- Socrata floating timestamps are Chicago local time; kept as `timestamp` (no tz). -#}
{% macro to_ts(col) -%}
(case when {{ col }} ~ '^\d{4}-\d{2}-\d{2}' then {{ col }}::timestamp end)
{%- endmacro %}

{% macro to_date(col) -%}
(case when {{ col }} ~ '^\d{4}-\d{2}-\d{2}' then left({{ col }}, 10)::date end)
{%- endmacro %}

{% macro to_bool(col) -%}
(case lower(btrim({{ col }})) when 'true' then true when 'false' then false when 'y' then true when 'n' then false end)
{%- endmacro %}

{#- Point from lat/lon text, only when inside a generous Chicago bounding box. -#}
{% macro point_geom(lat, lon) -%}
(case when {{ to_num(lat) }} between 41.6 and 42.1 and {{ to_num(lon) }} between -88.0 and -87.5
      then st_setsrid(st_makepoint({{ to_num(lon) }}::float8, {{ to_num(lat) }}::float8), 4326) end)
{%- endmacro %}

{#- 10-digit building PIN from any PIN text ("17-15-308-039-1001" -> "1715308039"). -#}
{% macro pin10_from(col) -%}
(case when length(regexp_replace(coalesce({{ col }}, ''), '[^0-9]', '', 'g')) >= 10
      then left(regexp_replace({{ col }}, '[^0-9]', '', 'g'), 10) end)
{%- endmacro %}

{#- "Now" in Chicago local time (overridable with --vars '{reference_ts: ...}'). -#}
{% macro chicago_now() -%}
{%- if var('reference_ts') -%}('{{ var("reference_ts") }}'::timestamp){%- else -%}(now() at time zone 'America/Chicago')::timestamp{%- endif -%}
{%- endmacro %}

{#- The 311 anti-retaliation window: 12 months ending 30 days ago. -#}
{% macro sr311_window_start() -%}({{ chicago_now() }} - interval '30 days' - interval '12 months'){%- endmacro %}
{% macro sr311_window_end() -%}({{ chicago_now() }} - interval '30 days'){%- endmacro %}

{#- Ward + Community Area by point-in-polygon against the subdivided boundaries. -#}
{% macro admin_area_joins(geom, alias='adm') -%}
left join lateral (
    select w.ward from {{ ref('wards_subdivided') }} w
    where {{ geom }} is not null and st_intersects(w.geom, {{ geom }}) limit 1
) {{ alias }}_w on true
left join lateral (
    select c.community_area_number from {{ ref('community_areas_subdivided') }} c
    where {{ geom }} is not null and st_intersects(c.geom, {{ geom }}) limit 1
) {{ alias }}_ca on true
{%- endmacro %}

{#- Latest successful ingestion per dataset (from the dlt runner's log). -#}
{% macro last_ingested_cte() -%}
select dataset_key, max(finished_at) as last_ingested_at
from {{ source('raw', '_zeus_ingestion_log') }}
where status = 'success'
group by dataset_key
{%- endmacro %}

{#- data_as_of = the oldest "last successful ingest" among the datasets a table depends on. -#}
{% macro data_as_of(dataset_keys) -%}
(select min(li.last_ingested_at) from ({{ last_ingested_cte() }}) li
  where li.dataset_key in ({% for k in dataset_keys %}'{{ k }}'{% if not loop.last %}, {% endif %}{% endfor %}))
{%- endmacro %}

{% macro source_freshness(dataset_keys) -%}
(select coalesce(jsonb_object_agg(li.dataset_key, li.last_ingested_at), '{}'::jsonb) from ({{ last_ingested_cte() }}) li
  where li.dataset_key in ({% for k in dataset_keys %}'{{ k }}'{% if not loop.last %}, {% endif %}{% endfor %}))
{%- endmacro %}

{#- Unnamed on purpose: during a table swap the old (backup) table still holds the previous
    index names until it is dropped, so a fixed name + IF NOT EXISTS would silently skip. -#}
{% macro create_index(columns, using='btree', unique=false) -%}
create {% if unique %}unique {% endif %}index on {{ this }} using {{ using }} ({{ columns | join(', ') }})
{%- endmacro %}
