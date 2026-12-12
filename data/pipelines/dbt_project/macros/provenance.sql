{#- Latest copy of each record (raw may briefly hold superseded copies). -#}
{% macro latest_per_key(source_relation, key) -%}
select distinct on ({{ key }}) *
from {{ source_relation }}
where {{ key }} is not null
order by {{ key }}, _ingested_at desc, _dlt_load_id desc
{%- endmacro %}

{#- Provenance columns required on every clean row (docs/contracts.md §0). -#}
{% macro provenance(dataset_id, record_id_expr) -%}
'{{ dataset_id }}'::text as _source_dataset,
({{ record_id_expr }})::text as _source_record_id,
_ingested_at::timestamptz as _ingested_at
{%- endmacro %}
