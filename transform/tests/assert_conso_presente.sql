{{ config(severity='error', warn_if='>0', error_if='>10') }}
-- Toute demi-heure passée doit avoir une consommation.
-- Ne compte pas les dernières demi-heures que RTE n'a pas encore publiées (délai ~1 h) :
-- un trou est une valeur manquante AVANT la dernière mesure publiée.
select date_heure_utc, conso_mw
from {{ ref('fct_conso_demi_heure') }}
where conso_mw is null
  and not est_futur
  and date_heure_utc < (
      select max(date_heure_utc) from {{ ref('fct_conso_demi_heure') }} where conso_mw is not null
  )
