-- Open-Meteo renvoie, par région, deux tableaux parallèles : les heures et les températures.
-- unnest() les « déplie » en lignes : une ligne par région et par heure.
with deplie as (
    select
        regexp_extract(filename, 'region_(\d+)\.json', 1) as code_region,
        unnest(hourly.time)           as heure_texte,
        unnest(hourly.temperature_2m) as temperature_c
    from {{ source('raw', 'meteo_horaire') }}
)

select
    code_region,
    strptime(heure_texte, '%Y-%m-%dT%H:%M') as date_heure_utc,
    temperature_c
from deplie
-- Les derniers jours ne sont pas encore disponibles dans les archives : valeurs vides.
where temperature_c is not null
