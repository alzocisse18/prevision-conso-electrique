"""Pipeline complet, de la donnée brute au tableau de bord.

    1. Ingestion  : RTE éCO2mix, météo (historique + prévisions), jours fériés
    2. Transformation et tests de qualité : dbt build
    3. Modèle     : évaluation, puis prévision des heures à venir
    4. Tableau de bord statique (site/)

Lancé chaque matin par GitHub Actions (.github/workflows/pipeline.yml).
Lancement local :  python -m conso_elec.pipeline
"""

import logging
import subprocess
import sys
from pathlib import Path

from conso_elec import tableau_de_bord
from conso_elec.ingestion import eco2mix, jours_feries, meteo
from conso_elec.ingestion.commun import configurer_journal
from conso_elec.modele import entrainer

logger = logging.getLogger(__name__)

DOSSIER_DBT = Path("transform")


def lancer_dbt() -> None:
    """dbt build : construit les tables ET exécute les tests. Un test en erreur arrête le pipeline."""
    dbt = Path(sys.executable).parent / "dbt"
    subprocess.run([str(dbt), "build"], cwd=DOSSIER_DBT, check=True)


def main() -> None:
    configurer_journal()
    etapes = [
        ("Ingestion RTE", eco2mix.main),
        ("Ingestion météo", meteo.main),
        ("Ingestion jours fériés", jours_feries.main),
        ("Transformation dbt", lancer_dbt),
        ("Modèle de prévision", entrainer.main),
        ("Tableau de bord", tableau_de_bord.main),
    ]
    for numero, (nom, etape) in enumerate(etapes, start=1):
        logger.info("=== %d/%d %s ===", numero, len(etapes), nom)
        etape()
    logger.info("Pipeline terminé.")


if __name__ == "__main__":
    main()
