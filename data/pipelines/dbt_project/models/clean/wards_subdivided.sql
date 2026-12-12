{{ config(post_hook=[create_index(['geom'], 'gist')]) }}

select
    ward,
    st_subdivide(geom, 128)::geometry(Polygon, 4326) as geom
from {{ ref('wards') }}
