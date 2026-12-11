"""Ingestion des données éCO2mix de RTE dans la couche brute (raw) de DuckDB.

Principe : on copie la source TELLE QUELLE, sans rien corriger.
Les nettoyages (changements d'heure, valeurs "ND", lignes vides) se font
dans la couche de transformation (dbt). Ainsi, on peut toujours revenir à l'original.

Lancement :  python -m conso_elec.ingestion.eco2mix
"""

import logging
import time
from pathlib import Path

import duckdb

from conso_elec.ingestion.commun import (
    CHEMIN_BASE,
    DOSSIER_RAW,
    charger,
    configurer_journal,
    telecharger,
)

logger = logging.getLogger(__name__)

# API publique d'ODRÉ (Open Data Réseaux Énergies), sans clé.
URL_EXPORT = (
    "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/"
    "{dataset}/exports/parquet"
)

# Les deux jeux de données nationaux. Ils sont complémentaires :
#  - cons_def : historique depuis 2012 (données définitives puis consolidées)
#  - tr       : temps réel, les derniers mois, mis à jour toutes les 15 min
DATASETS = {
    "eco2mix_cons_def": "eco2mix-national-cons-def",
    "eco2mix_tr": "eco2mix-national-tr",
}

# L'historique consolidé n'est mis à jour par RTE qu'environ une fois par mois, et son
# export complet (~19 Mo, généré à la demande) est lent et parfois instable.
# On ne le retélécharge donc que s'il a plus de 7 jours. Le temps réel, lui, est
# téléchargé à chaque fois.
TABLES_A_DUREE_DE_VIE = {"eco2mix_cons_def": 7 * 24 * 3600}

# Colonnes sans lesquelles le fichier est inutilisable.
COLONNES_OBLIGATOIRES = {"date_heure", "consommation", "prevision_j1"}


def verifier_parquet(chemin: Path) -> int:
    """Vérifie qu'un fichier Parquet est lisible et complet. Renvoie son nombre de lignes.

    Lève une ValueError si le fichier est tronqué, vide, ou s'il manque
    une colonne obligatoire. Mieux vaut échouer tôt et bruyamment
    que charger des données fausses sans s'en rendre compte.
    """
    con = duckdb.connect()
    try:
        colonnes = {
            ligne[0]
            for ligne in con.execute(
                "SELECT column_name FROM (DESCRIBE SELECT * FROM read_parquet(?))",
                [str(chemin)],
            ).fetchall()
        }
        nb_lignes = con.execute(
            "SELECT count(*) FROM read_parquet(?)", [str(chemin)]
        ).fetchone()[0]
    except duckdb.Error as erreur:
        raise ValueError(f"Fichier Parquet illisible (tronqué ?) : {chemin}") from erreur
    finally:
        con.close()

    manquantes = COLONNES_OBLIGATOIRES - colonnes
    if manquantes:
        raise ValueError(f"Colonnes manquantes dans {chemin} : {sorted(manquantes)}")
    if nb_lignes == 0:
        raise ValueError(f"Fichier vide : {chemin}")
    return nb_lignes


def est_a_jour(chemin: Path, age_max_s: float) -> bool:
    """Vrai si le fichier existe, est récent et lisible : inutile de le retélécharger."""
    if not chemin.exists() or time.time() - chemin.stat().st_mtime > age_max_s:
        return False
    try:
        verifier_parquet(chemin)
    except ValueError:
        return False
    return True


def main() -> None:
    configurer_journal()
    CHEMIN_BASE.parent.mkdir(parents=True, exist_ok=True)

    with duckdb.connect(str(CHEMIN_BASE)) as con:
        for table, dataset in DATASETS.items():
            chemin = DOSSIER_RAW / f"{table}.parquet"
            age_max = TABLES_A_DUREE_DE_VIE.get(table)
            if age_max and est_a_jour(chemin, age_max):
                logger.info("%s : fichier de moins de %d jours, réutilisé", table, age_max // 86400)
            else:
                telecharger(URL_EXPORT.format(dataset=dataset), chemin)
            nb = verifier_parquet(chemin)
            logger.info("%s : fichier valide, %d lignes", table, nb)
            nb = charger(con, table, "read_parquet(?)", [str(chemin)])
            logger.info("raw.%s : %d lignes chargées", table, nb)


if __name__ == "__main__":
    main()
