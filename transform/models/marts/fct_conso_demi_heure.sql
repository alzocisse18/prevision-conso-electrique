-- Série unique et continue : une ligne par demi-heure, de 2012 à J+1.
-- Quand un instant existe dans les deux sources, la donnée vérifiée (historique) l'emporte.

with toutes_sources as (
    select *, 1 as priorite from {{ ref('stg_eco2mix__historique') }}
    union all
    select *, 2 as priorite from {{ ref('stg_eco2mix__temps_reel') }}
)

select
    * exclude (priorite, charge_le_utc),
    -- Ligne future = postérieure au téléchargement. On se fonde sur le TEMPS et non sur
    -- l'absence de consommation : sinon une donnée manquante dans le passé passerait
    -- pour une prévision, et aucun test ne pourrait la détecter.
    date_heure_utc > charge_le_utc as est_futur
from toutes_sources
qualify row_number() over (partition by date_heure_utc order by priorite) = 1
