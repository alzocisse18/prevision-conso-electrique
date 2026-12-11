"""Construction des variables explicatives du modèle de prévision.

Règle d'or : n'utiliser que ce qui est CONNU au moment de la prévision.
On prévoit le lendemain (J+1) dans la journée de J. On connaît donc :
  - le calendrier (heure, jour, fériés) ;
  - la température prévue ;
  - la consommation jusqu'à J (donc J+1 moins 2 jours, et J+1 moins 7 jours).
La consommation de la veille (J+1 moins 1 jour) n'est PAS entièrement connue :
l'utiliser serait une « fuite de données » qui gonflerait artificiellement les scores.
"""

import duckdb
import pandas as pd

SEUIL_CHAUFFAGE_C = 15.5  # mesuré dans l'analyse (notebook, partie 1)

VARIABLES = [
    "demi_heure",        # 0 à 47, en heure de Paris
    "jour_semaine",      # 1 = lundi … 7 = dimanche
    "est_ferie",
    "jour_annee",        # saisonnalité : durée du jour, vacances
    "temperature_france_c",
    "temperature_24h_c",  # inertie thermique des bâtiments
    "degres_froid",
    "conso_j2_mw",       # même demi-heure, 2 jours avant
    "conso_j7_mw",       # même demi-heure, 7 jours avant
]
CIBLE = "conso_mw"


def charger_donnees(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Lit la table d'analyse produite par dbt, triée dans le temps."""
    return con.sql("""
        select date_heure_utc, date_heure_paris, date_locale, heure_locale, minute_locale,
               jour_semaine, est_ferie, conso_mw, prevision_j1_mw, temperature_france_c,
               source_meteo, est_futur
        from marts.fct_conso_enrichie
        order by date_heure_utc
    """).df()


def decaler(df: pd.DataFrame, colonne: str, decalage: pd.Timedelta) -> pd.Series:
    """Valeur de `colonne` à l'instant (t - décalage), recherchée par la DATE et non par la position.

    Décaler par position (shift) serait faux : la série a des trous (passage à
    l'heure d'hiver), et la ligne « 96 positions avant » ne serait plus « 2 jours avant ».
    """
    serie = df.set_index("date_heure_utc")[colonne]
    return pd.Series(serie.reindex(df["date_heure_utc"] - decalage).to_numpy(), index=df.index)


def construire_variables(df: pd.DataFrame) -> pd.DataFrame:
    """Ajoute les variables explicatives à une copie du tableau."""
    sortie = df.copy()
    sortie["demi_heure"] = sortie["heure_locale"] * 2 + sortie["minute_locale"] // 30
    sortie["est_ferie"] = sortie["est_ferie"].astype(int)
    sortie["jour_annee"] = pd.to_datetime(sortie["date_locale"]).dt.dayofyear
    sortie["temperature_24h_c"] = (
        sortie.set_index("date_heure_utc")["temperature_france_c"]
        .rolling("24h", min_periods=24).mean().to_numpy()
    )
    sortie["degres_froid"] = (SEUIL_CHAUFFAGE_C - sortie["temperature_france_c"]).clip(lower=0)
    sortie["conso_j2_mw"] = decaler(sortie, "conso_mw", pd.Timedelta(days=2))
    sortie["conso_j7_mw"] = decaler(sortie, "conso_mw", pd.Timedelta(days=7))
    return sortie
