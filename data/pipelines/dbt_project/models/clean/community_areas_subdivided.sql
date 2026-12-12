{{ config(post_hook=[create_index(['geom'], 'gist')]) }}

-- Small polygons make point-in-polygon joins for millions of records fast.
select
    community_area_number,
    st_subdivide(geom, 128)::geometry(Polygon, 4326) as geom
from {{ ref('community_areas') }}
