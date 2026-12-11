"""Génère le tableau de bord statique (dossier site/), publié chaque jour sur GitHub Pages.

Contenu : la prévision des prochaines heures (modèle et RTE), les scores sur la
période de test et les graphiques d'analyse.

Lancement :  python -m conso_elec.tableau_de_bord
"""

import html
import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import pandas as pd

from conso_elec.graphiques import BLEU, ENCRE, ORANGE, appliquer_style, etiqueter_fins, fr, titrer
from conso_elec.ingestion.commun import CHEMIN_BASE, configurer_journal
from conso_elec.modele.entrainer import FIGURES, PREVISION, RESULTATS

logger = logging.getLogger(__name__)

SITE = Path("site")
URL_SITE = "https://alzocisse18.github.io/prevision-conso-electrique/"
DESCRIPTION = ("Pipeline de données mis à jour chaque matin : données RTE et météo, dbt, "
               "analyse de la sobriété depuis 2022 et prévision du lendemain au niveau de RTE.")


def figure_prevision(con: duckdb.DuckDBPyConnection, prevision: pd.DataFrame) -> str:
    """Graphique : consommation réelle des dernières 24 h, puis prévisions modèle et RTE."""
    debut = prevision["date_heure_utc"].min() - pd.Timedelta(hours=24)
    reel = con.execute(
        "select date_heure_paris, conso_mw from marts.fct_conso_enrichie "
        "where date_heure_utc >= ? and conso_mw is not null order by 1", [debut]).df()

    fig, ax = plt.subplots(figsize=(10, 4.8))
    ax.plot(reel["date_heure_paris"], reel["conso_mw"] / 1000, color=ENCRE, lw=2.5)
    ax.plot(prevision["date_heure_paris"], prevision["prevision_j1_mw"] / 1000, color=ORANGE)
    ax.plot(prevision["date_heure_paris"], prevision["prevision_modele_mw"] / 1000, color=BLEU)
    x_fin = prevision["date_heure_paris"].iloc[-1] + pd.Timedelta(hours=1)
    ax.text(reel["date_heure_paris"].iloc[-1], reel["conso_mw"].iloc[-1] / 1000 + 2.5, "Réel",
            color=ENCRE, ha="right", fontsize=10.5)
    # La prévision RTE peut s'arrêter avant la nôtre : on étiquette sa dernière valeur connue.
    fins = {"Modèle": prevision["prevision_modele_mw"].dropna().iloc[-1] / 1000}
    if prevision["prevision_j1_mw"].notna().any():
        fins["RTE"] = prevision["prevision_j1_mw"].dropna().iloc[-1] / 1000
    etiqueter_fins(ax, x_fin, fins, ecart_min=1.8)
    ax.set_xlim(reel["date_heure_paris"].iloc[0], x_fin + pd.Timedelta(hours=4))
    ax.xaxis.set_major_locator(plt.matplotlib.dates.HourLocator(byhour=[0, 6, 12, 18]))
    ax.xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%d/%m\n%H h"))
    ax.set_ylabel("Consommation (GW)")
    dernier_jour = prevision[prevision["date_heure_paris"].dt.date == prevision["date_heure_paris"].dt.date.max()]
    pic = dernier_jour.loc[dernier_jour["prevision_modele_mw"].idxmax()]
    titrer(ax, f"Pic prévu par le modèle : {fr(pic['prevision_modele_mw'] / 1000)} GW le "
               f"{pic['date_heure_paris']:%d/%m à %H h %M}",
           "Consommation par demi-heure, heure de Paris : réel des dernières 24 h, puis prévisions")
    nom = "prevision.png"
    fig.savefig(SITE / nom)
    plt.close(fig)
    return nom


def tuile(valeur: str, libelle: str) -> str:
    return f'<div class="tuile"><div class="valeur">{valeur}</div><div class="libelle">{libelle}</div></div>'


def generer() -> Path:
    appliquer_style()
    SITE.mkdir(exist_ok=True)
    resultats = json.loads(RESULTATS.read_text())
    prevision = pd.read_csv(PREVISION, parse_dates=["date_heure_utc", "date_heure_paris"])

    with duckdb.connect(str(CHEMIN_BASE), read_only=True) as con:
        nom_prevision = figure_prevision(con, prevision) if len(prevision) else None

    for figure in sorted(FIGURES.glob("*.png")):
        shutil.copy(figure, SITE / figure.name)

    m, r, n = resultats["modele"], resultats["rte_j1"], resultats["naif_j7"]
    debut, fin = resultats["periode_test"]
    maj = datetime.now(timezone.utc).strftime("%d/%m/%Y à %H:%M UTC")
    figures_analyse = "".join(
        f'<figure><img src="{f.name}" alt="{html.escape(f.stem)}" loading="lazy"></figure>'
        for f in sorted(FIGURES.glob("*.png")))
    bloc_prevision = (f'<figure><img src="{nom_prevision}" alt="Prévision des prochaines heures"></figure>'
                      if nom_prevision else "<p>Aucune prévision disponible aujourd'hui.</p>")

    page = f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Prévision conso électrique</title>
<meta name="description" content="{DESCRIPTION}">
<!-- Aperçu affiché par LinkedIn, Slack, etc. quand on partage le lien (protocole Open Graph) -->
<meta property="og:type" content="website">
<meta property="og:title" content="Prévision de la consommation électrique française">
<meta property="og:description" content="{DESCRIPTION}">
<meta property="og:url" content="{URL_SITE}">
<meta property="og:image" content="{URL_SITE}02_sobriete_correction_climatique.png">
<meta name="twitter:card" content="summary_large_image">
<style>
  :root {{ --fond: #f9f9f9; --carte: #ffffff; --encre: #191919; --encre-2: #666666; --bord: #e7e7e7; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --fond: #0b0b0b; --carte: #191919; --encre: #efefef; --encre-2: #9c9c9c; --bord: #303030; }}
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: var(--fond); color: var(--encre);
         font: 16px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }}
  main {{ max-width: 1000px; margin: 0 auto; padding: 32px 16px 64px; }}
  h1 {{ font-size: 28px; margin: 0 0 4px; }}
  h2 {{ font-size: 20px; margin: 40px 0 12px; }}
  .sous-titre, .note {{ color: var(--encre-2); }}
  .note {{ font-size: 14px; }}
  .tuiles {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }}
  .tuile {{ background: var(--carte); border: 1px solid var(--bord); border-radius: 10px; padding: 16px; }}
  .valeur {{ font-size: 30px; font-weight: 700; }}
  .libelle {{ color: var(--encre-2); font-size: 14px; }}
  figure {{ margin: 0 0 16px; background: #fff; border: 1px solid var(--bord); border-radius: 10px;
           padding: 8px; }}
  img {{ width: 100%; height: auto; display: block; }}
  a {{ color: #257de0; }}
</style>
</head>
<body>
<main>
  <h1>Prévision de la consommation électrique française</h1>
  <p class="sous-titre">Mis à jour automatiquement chaque matin · dernière mise à jour le {maj}</p>

  <h2>Les prochaines heures</h2>
  {bloc_prevision}

  <h2>Performance sur la période de test ({debut} → {fin})</h2>
  <div class="tuiles">
    {tuile(fr(m["mape_pct"], 2) + " %", "Erreur moyenne du modèle")}
    {tuile(fr(r["mape_pct"], 2) + " %", "Erreur moyenne de RTE (prévision J-1)")}
    {tuile(fr(n["mape_pct"], 2) + " %", "Méthode naïve « comme il y a 7 jours »")}
  </div>
  <p class="note">{html.escape(resultats["avertissement"])}</p>

  <h2>Analyses</h2>
  {figures_analyse}

  <p class="note">Code, méthode et limites :
    <a href="https://github.com/alzocisse18/prevision-conso-electrique">dépôt GitHub</a>.
    Données : RTE éCO2mix (ODRÉ), Open-Meteo, geo.api.gouv.fr, calendrier.api.gouv.fr.</p>
</main>
</body>
</html>
"""
    chemin = SITE / "index.html"
    chemin.write_text(page)
    return chemin


def main() -> None:
    configurer_journal()
    logger.info("Tableau de bord généré : %s", generer())


if __name__ == "__main__":
    main()
