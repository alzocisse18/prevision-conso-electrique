{#-
    Nettoyage commun aux deux sources éCO2mix (historique et temps réel).
    Écrit une seule fois ici, utilisé par les deux modèles de staging.

    1. Ne garde que les demi-heures (:00 et :30) : pas de temps commun aux deux sources.
    2. Supprime les doublons du passage à l'heure d'été : pour un même instant,
       on garde la ligne dont l'heure affichée correspond à l'heure réelle à Paris.
    3. Convertit les colonnes en nombres ; les valeurs « ND » deviennent NULL.
    4. Renomme les colonnes avec leur unité.
-#}
{% macro nettoyer_eco2mix(table_source) %}

with source as (
    select * from {{ source('raw', table_source) }}
),

demi_heures as (
    select * from source
    where extract(minute from date_heure) in (0, 30)
),

dedoublonne as (
    select * from demi_heures
    qualify row_number() over (
        partition by date_heure
        order by (strftime(timezone('Europe/Paris', date_heure), '%H:%M') = heure) desc
    ) = 1
)

select
    timezone('UTC', date_heure)          as date_heure_utc,
    timezone('Europe/Paris', date_heure) as date_heure_paris,
    nature                               as statut_donnee,

    try_cast(consommation as integer)    as conso_mw,
    try_cast(prevision_j1 as integer)    as prevision_j1_mw,
    try_cast(prevision_j  as integer)    as prevision_j_mw,

    try_cast(nucleaire    as integer)    as prod_nucleaire_mw,
    try_cast(eolien       as integer)    as prod_eolien_mw,
    try_cast(solaire      as integer)    as prod_solaire_mw,
    try_cast(hydraulique  as integer)    as prod_hydraulique_mw,
    try_cast(gaz          as integer)    as prod_gaz_mw,
    try_cast(charbon      as integer)    as prod_charbon_mw,
    try_cast(fioul        as integer)    as prod_fioul_mw,
    try_cast(bioenergies  as integer)    as prod_bioenergies_mw,
    try_cast(pompage      as integer)    as pompage_mw,
    try_cast(ech_physiques as integer)   as echanges_mw,
    try_cast(taux_co2     as integer)    as taux_co2_g_kwh,

    -- Moment où la donnée a été téléchargée : sert à distinguer passé et futur.
    timezone('UTC', _charge_le)          as charge_le_utc

from dedoublonne

{% endmacro %}
