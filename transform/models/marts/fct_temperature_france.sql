-- « Température France » : moyenne des 12 régions continentales, pondérée par leur population.
-- Un degré de moins en Île-de-France (12 M hab.) pèse plus sur la consommation
-- qu'un degré de moins dans une région de 2 M d'habitants.

with points as (
    select * from {{ ref('stg_meteo__points') }}
),

mesures as (
    select * from {{ ref('stg_meteo__horaire') }}
)

select
    mesures.date_heure_utc,
    round(sum(mesures.temperature_c * points.population_region)
          / sum(points.population_region), 2)             as temperature_france_c,
    count(*)                                               as nb_regions
from mesures
inner join points using (code_region)
group by mesures.date_heure_utc
-- On n'accepte une heure que si toutes les régions sont présentes :
-- sinon la moyenne serait biaisée vers les régions disponibles.
having count(*) = (select count(*) from points)
