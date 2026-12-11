-- Table d'analyse : une ligne par demi-heure, avec la consommation,
-- la température France et le calendrier. Base de l'analyse et du modèle de prévision.

with conso as (
    select * from {{ ref('fct_conso_demi_heure') }}
),

temperature as (
    select * from {{ ref('fct_temperature_france') }}
),

feries as (
    select * from {{ ref('stg_jours_feries') }}
)

select
    conso.date_heure_utc,
    conso.date_heure_paris,
    conso.conso_mw,
    conso.prevision_j1_mw,
    conso.prevision_j_mw,
    conso.est_futur,

    -- La météo est horaire, la conso semi-horaire : 14:30 reçoit la température de 14:00.
    temperature.temperature_france_c,
    temperature.source_meteo,

    -- Calendrier, en heure de Paris : c'est l'heure locale qui rythme les comportements.
    cast(conso.date_heure_paris as date)          as date_locale,
    hour(conso.date_heure_paris)                  as heure_locale,
    minute(conso.date_heure_paris)                as minute_locale,
    isodow(conso.date_heure_paris)                as jour_semaine,   -- 1 = lundi, 7 = dimanche
    isodow(conso.date_heure_paris) >= 6           as est_week_end,
    feries.date_ferie is not null                 as est_ferie,
    feries.nom_ferie,
    month(conso.date_heure_paris)                 as mois,
    year(conso.date_heure_paris)                  as annee

from conso
left join temperature
    on temperature.date_heure_utc = date_trunc('hour', conso.date_heure_utc)
left join feries
    on feries.date_ferie = cast(conso.date_heure_paris as date)
