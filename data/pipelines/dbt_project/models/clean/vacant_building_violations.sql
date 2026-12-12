-- Vacant and Abandoned Buildings - Violations (kc9i-wq85). Respondent names are not ingested.
-- No natural unique id in the source: _source_record_id is the Socrata row id (`:id`).
with src as (
    {{ latest_per_key(source('raw', 'chi_vacant_violations'), '_socrata_id') }}
),

typed as (
    select
        _socrata_id,
        nullif(btrim(docket_number), '') as docket_number,
        nullif(btrim(violation_number), '') as violation_number,
        {{ to_date('issued_date') }} as issued_date,
        nullif(btrim(issuing_department), '') as issuing_department,
        {{ to_ts('last_hearing_date') }} as last_hearing_at,
        nullif(btrim(property_address), '') as address,
        nullif(btrim(violation_type), '') as violation_type,
        nullif(btrim(disposition_description), '') as disposition_description,
        {{ to_num('total_fines') }} as total_fines,
        {{ to_num('current_amount_due') }} as current_amount_due,
        clean.normalize_address(property_address) as normalized_address,
        {{ point_geom('latitude', 'longitude') }} as geom,
        {{ provenance('kc9i-wq85', '_socrata_id') }}
    from src
),

linked as (
    {{ link_buildings('typed') }}
)

select
    l.*,
    adm_w.ward,
    adm_ca.community_area_number
from linked l
{{ admin_area_joins('l.geom') }}
