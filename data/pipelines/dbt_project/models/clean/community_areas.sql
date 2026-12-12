{{ config(post_hook=[create_index(['geom'], 'gist')]) }}

with src as (
    {{ latest_per_key(source('raw', 'chi_community_areas'), 'area_numbe') }}
)

select
    {{ to_int('area_numbe') }} as community_area_number,
    -- Source names are upper case ("LAKE VIEW"); title-case with the few Chicago spellings fixed.
    case upper(btrim(community))
        when 'OHARE' then 'O''Hare'
        when 'MCKINLEY PARK' then 'McKinley Park'
        else initcap(btrim(community))
    end as community_area_name,
    st_multi(st_collectionextract(st_makevalid(st_setsrid(st_geomfromgeojson(the_geom), 4326)), 3))::geometry(MultiPolygon, 4326) as geom,
    {{ provenance('igwz-8jzy', 'area_numbe') }}
from src
