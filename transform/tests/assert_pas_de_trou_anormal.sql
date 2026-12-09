-- Échoue s'il manque plus d'une heure de données d'affilée.
-- Tolère le trou connu du passage à l'heure d'hiver (1 h 30 entre deux mesures).
with ecarts as (
    select
        date_heure_utc,
        lead(date_heure_utc) over (order by date_heure_utc) - date_heure_utc as ecart
    from {{ ref('fct_conso_demi_heure') }}
)
select * from ecarts
where ecart > interval 90 minute
