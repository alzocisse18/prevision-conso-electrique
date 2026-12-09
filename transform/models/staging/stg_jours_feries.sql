-- L'API renvoie un seul objet JSON {"2024-01-01": "1er janvier", ...}.
-- json_each() le transforme en une ligne par jour férié.
select
    cast(jour.key as date)        as date_ferie,
    jour.value ->> '$'            as nom_ferie
from {{ source('raw', 'jours_feries') }} as brut,
     json_each(brut.donnees) as jour
