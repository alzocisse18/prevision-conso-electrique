-- Sur 2012-2026, la consommation va de 29 GW (nuit d'été) à 102 GW (record du 8 février 2012).
-- Une valeur hors de [20 000 ; 110 000] MW trahit une erreur de données ou de conversion.
select date_heure_utc, conso_mw
from {{ ref('fct_conso_demi_heure') }}
where conso_mw not between 20000 and 110000
