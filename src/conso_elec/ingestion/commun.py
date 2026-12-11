"""Briques communes à toutes les ingestions : téléchargement sûr et chargement en couche brute."""

import logging
import time
from pathlib import Path

import duckdb
import requests

logger = logging.getLogger(__name__)

DOSSIER_RAW = Path("data/raw")
CHEMIN_BASE = Path("data/conso_elec.duckdb")

# On s'identifie honnêtement auprès des API publiques.
ENTETES = {"User-Agent": "prevision-conso-electrique/0.1 (projet etudiant open source)"}

TENTATIVES = 4


class ErreurPassagere(Exception):
    """Erreur qui peut disparaître si l'on réessaie (serveur surchargé, limite de débit)."""


def telecharger(url: str, destination: Path, params: dict | None = None) -> Path:
    """Télécharge une URL dans un fichier, de façon atomique.

    On écrit d'abord dans un fichier temporaire, renommé seulement si le
    téléchargement est allé au bout : un fichier à moitié téléchargé ne peut
    jamais remplacer un bon fichier.
    Les erreurs passagères (coupure réseau, délai dépassé, limite de débit 429,
    erreur serveur 5xx) déclenchent de nouveaux essais, espacés de plus en plus.
    Les autres erreurs (404, 403…) arrêtent tout de suite : réessayer n'y changerait rien.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporaire = destination.with_name(destination.name + ".part")

    for tentative in range(1, TENTATIVES + 1):
        try:
            # timeout = (connexion, lecture) en secondes ; certains exports sont générés à la volée.
            with requests.get(
                url, params=params, headers=ENTETES, stream=True, timeout=(10, 600)
            ) as reponse:
                if reponse.status_code == 429 or reponse.status_code >= 500:
                    raise ErreurPassagere(f"HTTP {reponse.status_code}")
                reponse.raise_for_status()  # autre erreur 4xx : définitive
                with open(temporaire, "wb") as fichier:
                    for morceau in reponse.iter_content(chunk_size=1 << 20):
                        fichier.write(morceau)
            break
        except (ErreurPassagere, requests.ConnectionError, requests.Timeout) as erreur:
            if tentative == TENTATIVES:
                raise
            attente = 30 * tentative
            logger.warning("Échec temporaire (%s), essai %d/%d dans %d s",
                           erreur, tentative + 1, TENTATIVES, attente)
            time.sleep(attente)

    temporaire.replace(destination)
    logger.info("Reçu %s (%.1f Mo)", destination.name, destination.stat().st_size / 1e6)
    return destination


def charger(con: duckdb.DuckDBPyConnection, table: str, lecture: str, params: list) -> int:
    """Crée (ou remplace) la table raw.<table> à partir d'une fonction de lecture DuckDB.

    `lecture` est par exemple « read_parquet(?) » ou « read_json(?) ».
    Rechargement complet : simple, et relancer ne crée jamais de doublon.
    On ajoute la date de chargement, utile pour la traçabilité.
    """
    con.execute("CREATE SCHEMA IF NOT EXISTS raw")
    con.execute(
        f"""
        CREATE OR REPLACE TABLE raw.{table} AS
        SELECT *, current_timestamp AS _charge_le
        FROM {lecture}
        """,
        params,
    )
    return con.execute(f"SELECT count(*) FROM raw.{table}").fetchone()[0]


def configurer_journal() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
