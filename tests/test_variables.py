"""Tests des variables du modèle, en particulier l'absence de fuite de données."""

import pandas as pd

from conso_elec.modele.variables import construire_variables, decaler


def serie(debut="2024-10-20 00:00", periodes=48 * 10):
    """Série semi-horaire factice : la consommation vaut le numéro de la ligne."""
    utc = pd.date_range(debut, periods=periodes, freq="30min")
    paris = utc + pd.Timedelta(hours=1)
    return pd.DataFrame({
        "date_heure_utc": utc,
        "date_locale": paris.normalize(),
        "heure_locale": paris.hour,
        "minute_locale": paris.minute,
        "jour_semaine": paris.dayofweek + 1,
        "est_ferie": False,
        "conso_mw": range(periodes),
        "temperature_france_c": 10.0,
    })


def test_decalage_par_date_et_non_par_position():
    df = serie()
    # On retire une heure (comme au passage à l'heure d'hiver) : un décalage par position serait faux.
    df = df.drop(index=[100, 101]).reset_index(drop=True)
    j2 = decaler(df, "conso_mw", pd.Timedelta(days=2))
    ligne = df.index[df["date_heure_utc"] == pd.Timestamp("2024-10-24 00:00")][0]
    # 2 jours avant = 22/10 00:00, qui est la ligne n° 96 de la série d'origine.
    assert j2[ligne] == 96


def test_pas_de_valeur_inventee_au_debut():
    j7 = decaler(serie(), "conso_mw", pd.Timedelta(days=7))
    assert j7.iloc[: 48 * 7].isna().all()  # rien n'existe 7 jours avant le début


def test_variables_calendrier_et_temperature():
    v = construire_variables(serie())
    assert v["demi_heure"].between(0, 47).all()
    assert (v["degres_froid"] == 5.5).all()  # seuil 15,5 °C - 10 °C
