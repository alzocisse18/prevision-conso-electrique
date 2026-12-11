-- « Température France » : moyenne des 12 régions continentales, pondérée par leur population.
-- Un degré de moins en Île-de-France (12 M hab.) pèse plus sur la consommation
-- qu'un degré de moins dans une région de 2 M d'habitants.
-- Les températures observées (archives) priment ; les prévisions complètent les heures à venir.

with points as (
    select * from {{ ref('stg_meteo__points') }}
),

toutes_mesures as (
    select *, 'observée' as source_meteo, 1 as priorite from {{ ref('stg_meteo__horaire') }}
    union all
    select *, 'prévue'   as source_meteo, 2 as priorite from {{ ref('stg_meteo__prevision') }}
),

mesures as (
    select * from toutes_mesures
    qualify row_number() over (partition by code_region, date_heure_utc order by priorite) = 1
)

select
    mesures.date_heure_utc,
    round(sum(mesures.temperature_c * points.population_region)
          / sum(points.population_region), 2)             as temperature_france_c,
    -- 'prévue' dès qu'au moins une région n'est pas encore observée.
    max(mesures.source_meteo)                              as source_meteo,
    count(*)                                               as nb_regions
from mesures
inner join points using (code_region)
group by mesures.date_heure_utc
-- On n'accepte une heure que si toutes les régions sont présentes :
-- sinon la moyenne serait biaisée vers les régions disponibles.
having count(*) = (select count(*) from points)
