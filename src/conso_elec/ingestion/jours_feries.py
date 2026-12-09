"""Ingestion des jours fériés de métropole (calendrier.api.gouv.fr).

La réponse est un objet JSON {"2024-01-01": "1er janvier", ...}. On la stocke
telle quelle dans une colonne JSON ; dbt la découpe en lignes ensuite.

Lancement :  python -m conso_elec.ingestion.jours_feries
"""

import logging

import duckdb

from conso_elec.ingestion.commun import (
    CHEMIN_BASE,
    DOSSIER_RAW,
    charger,
    configurer_journal,
    telecharger,
)

logger = logging.getLogger(__name__)

URL_JOURS_FERIES = "https://calendrier.api.gouv.fr/jours-feries/metropole.json"


def main() -> None:
    configurer_journal()
    chemin = telecharger(URL_JOURS_FERIES, DOSSIER_RAW / "jours_feries.json")
    with duckdb.connect(str(CHEMIN_BASE)) as con:
        nb = charger(con, "jours_feries", "(SELECT content::JSON AS donnees FROM read_text(?))",
                     [str(chemin)])
        logger.info("raw.jours_feries : %d ligne (objet JSON complet)", nb)


if __name__ == "__main__":
    main()
