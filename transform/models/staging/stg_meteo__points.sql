select
    code_region,
    region,
    ville,
    latitude,
    longitude,
    population_region
from {{ source('raw', 'meteo_points') }}
