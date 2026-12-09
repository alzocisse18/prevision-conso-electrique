{{ config(severity='error', warn_if='>0', error_if='>10') }}
select date_heure_utc, conso_mw
from {{ ref('fct_conso_demi_heure') }}
where conso_mw is null and not est_futur 