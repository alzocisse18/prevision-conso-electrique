{#-
    Open-Meteo renvoie, par région, deux tableaux parallèles : les heures et les températures.
    unnest() les « déplie » en lignes : une ligne par région et par heure.
    Utilisé pour l'historique et pour les prévisions (même format).
-#}
{% macro deplier_open_meteo(table_source) %}
with deplie as (
    select
        regexp_extract(filename, 'region_(\d+)\.json', 1) as code_region,
        unnest(hourly.time)           as heure_texte,
        unnest(hourly.temperature_2m) as temperature_c
    from {{ source('raw', table_source) }}
)

select
    code_region,
    strptime(heure_texte, '%Y-%m-%dT%H:%M') as date_heure_utc,
    temperature_c
from deplie
where temperature_c is not null
{% endmacro %}
