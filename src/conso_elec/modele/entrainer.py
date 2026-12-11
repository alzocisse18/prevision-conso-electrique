"""Entraînement, évaluation et prévision de la consommation du lendemain.

1. Évaluation honnête : on entraîne sur le passé (jusqu'au 30/06/2025) et on mesure
   l'erreur sur une période jamais vue (depuis le 01/07/2025), en la comparant
   - à la prévision officielle de RTE faite la veille (prevision_j1) ;
   - à une méthode naïve : « comme il y a 7 jours ».
2. Prévision : on réentraîne sur toutes les données et on prévoit les heures à venir.

Lancement :  python -m conso_elec.modele.entrainer
"""

import json
import logging
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance

from conso_elec.graphiques import BLEU, ENCRE, ORANGE, appliquer_style, etiqueter_fins, titrer
from conso_elec.ingestion.commun import CHEMIN_BASE, configurer_journal
from conso_elec.modele.variables import (
    CIBLE,
    SEUIL_CHAUFFAGE_C,
    VARIABLES,
    charger_donnees,
    construire_variables,
)

logger = logging.getLogger(__name__)

# Les comportements ont changé avec la crise de 2022 (voir l'analyse) : on entraîne
# sur une période qui contient à la fois l'avant et l'après, les retards J-2/J-7
# permettant au modèle de suivre le niveau récent.
DEBUT_ENTRAINEMENT = "2016-01-01"
DEBUT_TEST = "2025-07-01"
ERREUR_METEO_C = 1.0  # ordre de grandeur de l'erreur d'une prévision de température à J+1

# Gradient boosting : une suite d'arbres de décision, chacun corrigeant les erreurs des précédents.
# Gère seul les effets non linéaires (seuil de chauffage) et les interactions (froid × heure).
PARAMETRES = dict(
    max_iter=600, learning_rate=0.05, max_leaf_nodes=63, min_samples_leaf=50,
    l2_regularization=1.0, early_stopping=False, random_state=42,
)

FIGURES = Path("docs/figures")
RESULTATS = Path("docs/resultats_modele.json")
PREVISION = Path("data/prevision.csv")


def entrainer(donnees: pd.DataFrame) -> HistGradientBoostingRegressor:
    lignes = donnees.dropna(subset=[CIBLE, *VARIABLES])
    modele = HistGradientBoostingRegressor(**PARAMETRES)
    modele.fit(lignes[VARIABLES], lignes[CIBLE])
    return modele


def erreurs(reel: pd.Series, prevu: pd.Series) -> dict:
    """MAE (erreur moyenne en GW) et MAPE (erreur moyenne en % de la consommation)."""
    ecart = (prevu - reel).abs()
    return {"mae_gw": round(ecart.mean() / 1000, 2), "mape_pct": round(100 * (ecart / reel).mean(), 2)}


def importance(modele: HistGradientBoostingRegressor, test: pd.DataFrame) -> dict:
    """Importance par permutation : de combien l'erreur (MAE, en GW) augmente-t-elle
    si l'on mélange au hasard une variable ? Plus ça augmente, plus le modèle en dépend."""
    echantillon = test.sample(min(len(test), 5000), random_state=42)
    resultat = permutation_importance(modele, echantillon[VARIABLES], echantillon[CIBLE],
                                      scoring="neg_mean_absolute_error", n_repeats=3, random_state=42)
    hausse_gw = resultat.importances_mean / 1000
    return {v: round(float(h), 2) for v, h in sorted(zip(VARIABLES, hausse_gw), key=lambda kv: -kv[1])}


def evaluer(df: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    passe = df[df["date_heure_utc"] >= DEBUT_ENTRAINEMENT]
    apprentissage = passe[passe["date_heure_utc"] < DEBUT_TEST]
    test = passe[(passe["date_heure_utc"] >= DEBUT_TEST) & ~passe["est_futur"]]
    # Même lignes pour les trois méthodes : comparaison à armes égales.
    test = test.dropna(subset=[CIBLE, "prevision_j1_mw", *VARIABLES]).copy()

    modele = entrainer(apprentissage)
    test["prevision_modele_mw"] = modele.predict(test[VARIABLES])

    # Test de robustesse : en conditions réelles, la température de demain est une PRÉVISION.
    # On simule une erreur de prévision météo d'environ 1 °C, la même toute la journée
    # (les erreurs de prévision sont persistantes), et on mesure la dégradation.
    rng = np.random.default_rng(42)
    jours = test["date_locale"].unique()
    bruit = pd.Series(rng.normal(0, ERREUR_METEO_C, len(jours)), index=jours)
    bruite = test.copy()
    for colonne in ("temperature_france_c", "temperature_24h_c"):
        bruite[colonne] = bruite[colonne] + bruite["date_locale"].map(bruit).to_numpy()
    bruite["degres_froid"] = (SEUIL_CHAUFFAGE_C - bruite["temperature_france_c"]).clip(lower=0)
    prevision_bruitee = modele.predict(bruite[VARIABLES])

    resultats = {
        "periode_test": [str(test["date_locale"].min().date()), str(test["date_locale"].max().date())],
        "nb_demi_heures": len(test),
        "modele": erreurs(test[CIBLE], test["prevision_modele_mw"]),
        "modele_meteo_bruitee": erreurs(test[CIBLE], pd.Series(prevision_bruitee, index=test.index)),
        "rte_j1": erreurs(test[CIBLE], test["prevision_j1_mw"]),
        "naif_j7": erreurs(test[CIBLE], test["conso_j7_mw"]),
        "importance_hausse_mae_gw": importance(modele, test),
        "avertissement": (
            "Sur la période de test, le modèle utilise la température OBSERVÉE, alors que RTE "
            "prévoit la veille avec des prévisions météo : la comparaison avantage le modèle. "
            "Avec une erreur météo simulée de 1 °C par jour, voir 'modele_meteo_bruitee'."
        ),
    }
    return resultats, test


def figure_semaine(test: pd.DataFrame) -> None:
    """Semaine la plus froide de la période de test : réel, RTE, modèle."""
    jours = test.groupby("date_locale")["temperature_france_c"].mean()
    debut = jours.rolling(7).mean().idxmin() - pd.Timedelta(days=6)
    semaine = test[(test["date_locale"] >= debut) & (test["date_locale"] < debut + pd.Timedelta(days=7))]

    fig, ax = plt.subplots(figsize=(11, 5))
    x = semaine["date_heure_paris"]
    ax.plot(x, semaine[CIBLE] / 1000, color=ENCRE, lw=2.5)
    ax.plot(x, semaine["prevision_j1_mw"] / 1000, color=ORANGE)
    ax.plot(x, semaine["prevision_modele_mw"] / 1000, color=BLEU)
    fin = semaine.iloc[-1]
    etiqueter_fins(ax, x.iloc[-1] + pd.Timedelta(hours=2),
                   {"Réel": fin[CIBLE] / 1000, "RTE (J-1)": fin["prevision_j1_mw"] / 1000,
                    "Modèle": fin["prevision_modele_mw"] / 1000}, ecart_min=1.8)
    ax.set_ylabel("Consommation (GW)")
    ax.set_xlim(x.iloc[0], x.iloc[-1] + pd.Timedelta(hours=16))
    ax.xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%d/%m"))
    titrer(ax, "Semaine la plus froide : le modèle surestime pendant les fêtes, RTE non",
           f"Consommation par demi-heure du {debut:%d/%m/%Y} au "
           f"{debut + pd.Timedelta(days=6):%d/%m/%Y} (période de test, jamais vue à l'entraînement)")
    fig.savefig(FIGURES / "04_prevision_semaine_froide.png")
    plt.close(fig)


def figure_erreur_mensuelle(test: pd.DataFrame) -> None:
    test = test.assign(mois=pd.to_datetime(test["date_locale"]).dt.to_period("M").dt.to_timestamp())
    par_mois = test.groupby("mois").apply(lambda g: pd.Series({
        "modele": 100 * ((g["prevision_modele_mw"] - g[CIBLE]).abs() / g[CIBLE]).mean(),
        "rte": 100 * ((g["prevision_j1_mw"] - g[CIBLE]).abs() / g[CIBLE]).mean(),
    }), include_groups=False)

    fig, ax = plt.subplots(figsize=(10, 4.8))
    ax.plot(par_mois.index, par_mois["rte"], color=ORANGE, marker="o", ms=6, mec="white", mew=2)
    ax.plot(par_mois.index, par_mois["modele"], color=BLEU, marker="o", ms=6, mec="white", mew=2)
    etiqueter_fins(ax, par_mois.index[-1] + pd.Timedelta(days=12),
                   {"RTE (J-1)": par_mois["rte"].iloc[-1], "Modèle": par_mois["modele"].iloc[-1]},
                   ecart_min=0.25)
    ax.set_ylim(0, max(par_mois.max()) * 1.25)
    ax.set_ylabel("Erreur moyenne (%)")
    ax.xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%m/%Y"))
    titrer(ax, "Mois par mois, ni le modèle ni RTE ne domine",
           "Erreur absolue moyenne en % de la consommation, période de test "
           "(le modèle utilise la météo observée : avantage)")
    fig.savefig(FIGURES / "05_erreur_mensuelle.png")
    plt.close(fig)


def prevoir(df: pd.DataFrame) -> pd.DataFrame:
    """Réentraîne sur tout l'historique et prévoit les demi-heures à venir."""
    modele = entrainer(df[(df["date_heure_utc"] >= DEBUT_ENTRAINEMENT) & ~df["est_futur"]])
    futur = df[df["est_futur"]].dropna(subset=VARIABLES).copy()
    futur["prevision_modele_mw"] = modele.predict(futur[VARIABLES]).round()
    return futur[["date_heure_utc", "date_heure_paris", "prevision_modele_mw",
                  "prevision_j1_mw", "temperature_france_c", "source_meteo"]]


def main() -> None:
    configurer_journal()
    appliquer_style()
    FIGURES.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(CHEMIN_BASE), read_only=True) as con:
        df = construire_variables(charger_donnees(con))

    resultats, test = evaluer(df)
    for methode in ("modele", "modele_meteo_bruitee", "rte_j1", "naif_j7"):
        logger.info("%-8s MAPE %.2f %%  MAE %.2f GW", methode,
                    resultats[methode]["mape_pct"], resultats[methode]["mae_gw"])
    figure_semaine(test)
    figure_erreur_mensuelle(test)

    futur = prevoir(df)
    PREVISION.parent.mkdir(parents=True, exist_ok=True)
    futur.to_csv(PREVISION, index=False)
    resultats["prevision"] = {
        "nb_demi_heures": len(futur),
        "jusqu_au": str(futur["date_heure_paris"].max()) if len(futur) else None,
    }
    RESULTATS.write_text(json.dumps(resultats, ensure_ascii=False, indent=2))
    logger.info("Prévision : %d demi-heures à venir -> %s", len(futur), PREVISION)


if __name__ == "__main__":
    main()
