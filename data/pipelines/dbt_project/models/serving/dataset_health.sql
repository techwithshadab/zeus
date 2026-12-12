-- One row per dataset key in the registry (docs/contracts.md §0), from ingestion metadata.
-- status: fresh    = last successful ingest within freshness_sla_hours
--         stale    = within 2x the SLA
--         degraded = older than 2x the SLA, never ingested, or the latest attempt failed
-- Status is evaluated when this model is built (every pipeline run); readers may
-- re-evaluate against now() using last_ingested_at and freshness_sla_hours.
with reg as (
    select * from {{ source('raw', '_zeus_dataset_registry') }}
),

ok as (
    select distinct on (dataset_key)
        dataset_key, finished_at as last_ingested_at, source_rows_updated_at, table_row_count
    from {{ source('raw', '_zeus_ingestion_log') }}
    where status = 'success'
    order by dataset_key, finished_at desc
),

latest_attempt as (
    select distinct on (dataset_key) dataset_key, status, started_at
    from {{ source('raw', '_zeus_ingestion_log') }}
    where status in ('success', 'failed')
    order by dataset_key, started_at desc
)

select
    reg.dataset_key::text as dataset_key,
    reg.dataset_id::text as dataset_id,
    reg.domain::text as portal,
    ok.last_ingested_at::timestamptz as last_ingested_at,
    ok.source_rows_updated_at::timestamptz as source_rows_updated_at,
    coalesce(ok.table_row_count, 0)::bigint as row_count,
    reg.freshness_sla_hours::int as freshness_sla_hours,
    (case
        when ok.last_ingested_at is null then 'degraded'
        when la.status = 'failed' and la.started_at > ok.last_ingested_at then 'degraded'
        when ok.last_ingested_at >= now() - make_interval(hours => reg.freshness_sla_hours) then 'fresh'
        when ok.last_ingested_at >= now() - make_interval(hours => 2 * reg.freshness_sla_hours) then 'stale'
        else 'degraded'
    end)::text as status,
    now()::timestamptz as data_as_of
from reg
left join ok on ok.dataset_key = reg.dataset_key
left join latest_attempt la on la.dataset_key = reg.dataset_key
