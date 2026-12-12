{#-
  Groundwork for Watches (architecture §15.4): SCD2 history of building violations, so
  Substantive Change rules can compare a violation's previous and current state.
  Disabled by default; enable with --vars '{enable_snapshots: true}'.
-#}
{% snapshot building_violations_snapshot %}
{{ config(
    enabled=var('enable_snapshots', false),
    target_schema='clean',
    unique_key='violation_id',
    strategy='check',
    check_cols=['violation_status', 'violation_status_date', 'violation_description', 'building_id'],
    invalidate_hard_deletes=true,
) }}
select violation_id, violation_status, violation_status_date, violation_description,
       violation_date, building_id, _source_record_id, _ingested_at
from {{ ref('building_violations') }}
{% endsnapshot %}
