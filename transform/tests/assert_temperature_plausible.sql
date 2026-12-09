-- En France continentale, une température moyenne nationale hors de [-15 ; 40] °C
-- trahirait une erreur (unités, inversion latitude/longitude, mauvaise pondération).
select date_heure_utc, temperature_france_c
from {{ ref('fct_temperature_france') }}
where temperature_france_c not between -15 and 40
