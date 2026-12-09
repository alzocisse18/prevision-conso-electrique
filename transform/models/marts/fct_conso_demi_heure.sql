-- Série unique et continue : une ligne par demi-heure, de 2012 à J+1.
-- Quand un instant existe dans les deux sources, la donnée vérifiée (historique) l'emporte.

with toutes_sources as (
    select *, 1 as priorite from {{ ref('stg_eco2mix__historique') }}
    union all
    select *, 2 as priorite from {{ ref('stg_eco2mix__temps_reel') }}
)

select
    * exclude (priorite),
    -- Lignes futures : la consommation n'est pas encore mesurée, seule la prévision RTE existe.
    conso_mw is null and prevision_j1_mw is not null as est_prevision_seule
from toutes_sources
qualify row_number() over (partition by date_heure_utc order by priorite) = 1
