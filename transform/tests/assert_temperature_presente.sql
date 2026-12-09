-- Toute demi-heure passée doit avoir une température.
-- Tolérance : les derniers jours, pas encore publiés dans les archives météo (≈ 1 semaine).
{{ config(severity='error', warn_if='>0', error_if='>400') }}
select date_heure_utc
from {{ ref('fct_conso_enrichie') }}
where temperature_france_c is null
  and not est_futur
