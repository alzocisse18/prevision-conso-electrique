"""Ingestion des données éCO2mix de RTE dans la couche brute (raw) de DuckDB.

Principe : on copie la source TELLE QUELLE, sans rien corriger.
Les nettoyages (changements d'heure, valeurs "ND", lignes vides) se feront
dans la couche de transformation. Ainsi, on peut toujours revenir à l'original.

Lancement :  python -m conso_elec.ingestion.eco2mix
"""

import logging
from pathlib import Path

import duckdb
import requests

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

# Colonnes sans lesquelles le fichier est inutilisable.
COLONNES_OBLIGATOIRES = {"date_heure", "consommation", "prevision_j1"}

DOSSIER_RAW = Path("data/raw")
CHEMIN_BASE = Path("data/conso_elec.duckdb")


def telecharger(dataset: str, destination: Path) -> Path:
    """Télécharge l'export Parquet d'un jeu de données ODRÉ.

    On écrit d'abord dans un fichier temporaire, puis on le renomme seulement
    si le téléchargement est allé au bout : un fichier à moitié téléchargé
    ne peut donc jamais remplacer un bon fichier.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporaire = destination.with_suffix(".part")
    url = URL_EXPORT.format(dataset=dataset)

    logger.info("Téléchargement de %s", url)
    # timeout = (connexion, lecture) en secondes. Le serveur peut mettre
    # plusieurs minutes à générer l'export complet, d'où la lecture longue.
    with requests.get(url, stream=True, timeout=(10, 600)) as reponse:
        reponse.raise_for_status()  # lève une erreur si code HTTP 4xx / 5xx
        with open(temporaire, "wb") as fichier:
            for morceau in reponse.iter_content(chunk_size=1 << 20):
                fichier.write(morceau)

    temporaire.replace(destination)
    logger.info("Reçu %.1f Mo", destination.stat().st_size / 1e6)
    return destination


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


def charger(con: duckdb.DuckDBPyConnection, chemin: Path, table: str) -> int:
    """Charge un fichier Parquet dans la table raw.<table>, en remplaçant son contenu.

    Rechargement complet (« full refresh ») : l'historique entier pèse ~20 Mo,
    le recharger à chaque fois est simple et évite toute une classe de bugs
    (doublons, lignes oubliées). On ajoute deux colonnes de traçabilité.
    """
    con.execute("CREATE SCHEMA IF NOT EXISTS raw")
    con.execute(
        f"""
        CREATE OR REPLACE TABLE raw.{table} AS
        SELECT *,
               current_timestamp AS _charge_le,
               ? AS _fichier_source
        FROM read_parquet(?)
        """,
        [chemin.name, str(chemin)],
    )
    return con.execute(f"SELECT count(*) FROM raw.{table}").fetchone()[0]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    CHEMIN_BASE.parent.mkdir(parents=True, exist_ok=True)

    with duckdb.connect(str(CHEMIN_BASE)) as con:
        for table, dataset in DATASETS.items():
            chemin = telecharger(dataset, DOSSIER_RAW / f"{table}.parquet")
            nb = verifier_parquet(chemin)
            logger.info("%s : fichier valide, %d lignes", table, nb)
            nb = charger(con, chemin, table)
            logger.info("raw.%s : %d lignes chargées", table, nb)


if __name__ == "__main__":
    main()
