{{ config(post_hook=[create_index(['geom'], 'gist')]) }}

with src as (
    {{ latest_per_key(source('raw', 'chi_wards_2023'), 'ward') }}
)

select
    {{ to_int('ward') }} as ward,
    st_multi(st_collectionextract(st_makevalid(st_setsrid(st_geomfromgeojson(the_geom), 4326)), 3))::geometry(MultiPolygon, 4326) as geom,
    {{ provenance('p293-wvbd', 'ward') }}
from src
