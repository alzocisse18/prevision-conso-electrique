"""Ingestion de la température horaire, pour construire une « température France ».

Méthode :
  1. Pour chaque région de France continentale (périmètre d'éCO2mix : ni Corse
     ni outre-mer), on récupère ses communes et leur population (geo.api.gouv.fr).
  2. Point de mesure = la commune la plus peuplée de la région.
  3. On télécharge l'historique horaire de température de ce point (Open-Meteo),
     ainsi que la prévision des prochains jours (pour prévoir la consommation de demain).
La moyenne pondérée par la population régionale est calculée ensuite dans dbt.

Lancement :  python -m conso_elec.ingestion.meteo
"""

import json
import logging
import time
from datetime import date

import duckdb

from conso_elec.ingestion.commun import (
    CHEMIN_BASE,
    DOSSIER_RAW,
    charger,
    configurer_journal,
    telecharger,
)

logger = logging.getLogger(__name__)

URL_REGIONS = "https://geo.api.gouv.fr/regions"
URL_COMMUNES = "https://geo.api.gouv.fr/communes"
URL_METEO = "https://archive-api.open-meteo.com/v1/archive"
# Prévisions : nécessaires pour prévoir la consommation de demain.
URL_PREVISION = "https://api.open-meteo.com/v1/forecast"

# Les données RTE commencent le 01/01/2012 à minuit heure de Paris, soit le 31/12/2011
# à 23:00 UTC. On démarre la météo la veille pour couvrir cette première heure.
DEBUT_HISTORIQUE = "2011-12-31"
CODE_CORSE = "94"
PAUSE_ENTRE_APPELS = 5  # secondes : on ménage l'API gratuite d'Open-Meteo

DOSSIER_METEO = DOSSIER_RAW / "meteo"
DOSSIER_GEO = DOSSIER_RAW / "geo"


def est_region_continentale(code_region: str) -> bool:
    """Régions métropolitaines continentales : codes ≥ 11, sauf la Corse (94).

    Les codes 01 à 06 sont l'outre-mer (Guadeloupe, Martinique, Guyane, La Réunion, Mayotte).
    """
    return int(code_region) >= 11 and code_region != CODE_CORSE


def choisir_point(communes: list[dict]) -> dict:
    """Renvoie la commune la plus peuplée et la population totale de la région."""
    plus_peuplee = max(communes, key=lambda c: c.get("population") or 0)
    longitude, latitude = plus_peuplee["centre"]["coordinates"]  # GeoJSON : [lon, lat]
    return {
        "ville": plus_peuplee["nom"],
        "latitude": latitude,
        "longitude": longitude,
        "population_region": sum(c.get("population") or 0 for c in communes),
    }


def construire_points() -> list[dict]:
    """Un point de mesure par région continentale, avec la population de la région."""
    # Téléchargement robuste (nouveaux essais) et réponses brutes conservées dans data/raw/geo/.
    regions = json.loads(telecharger(URL_REGIONS, DOSSIER_GEO / "regions.json").read_text())
    points = []
    for region in regions:
        if not est_region_continentale(region["code"]):
            continue
        communes = json.loads(telecharger(
            URL_COMMUNES,
            DOSSIER_GEO / f"communes_region_{region['code']}.json",
            params={"codeRegion": region["code"], "fields": "nom,population,centre"},
        ).read_text())
        point = {"code_region": region["code"], "region": region["nom"], **choisir_point(communes)}
        logger.info("%s : %s (%d hab. dans la région)", point["region"], point["ville"],
                    point["population_region"])
        points.append(point)
    return points


def main() -> None:
    configurer_journal()
    DOSSIER_METEO.mkdir(parents=True, exist_ok=True)

    points = construire_points()
    chemin_points = DOSSIER_RAW / "meteo_points.json"
    chemin_points.write_text(json.dumps(points, ensure_ascii=False, indent=2))

    fin = date.today().isoformat()
    for point in points:
        telecharger(
            URL_METEO,
            DOSSIER_METEO / f"region_{point['code_region']}.json",
            params={
                "latitude": point["latitude"],
                "longitude": point["longitude"],
                "start_date": DEBUT_HISTORIQUE,
                "end_date": fin,
                "hourly": "temperature_2m",
                "timezone": "GMT",  # tout en UTC, comme les données RTE
            },
        )
        time.sleep(PAUSE_ENTRE_APPELS)
        telecharger(
            URL_PREVISION,
            DOSSIER_METEO / f"prevision_region_{point['code_region']}.json",
            params={
                "latitude": point["latitude"],
                "longitude": point["longitude"],
                "hourly": "temperature_2m",
                "past_days": 2,
                "forecast_days": 3,
                "timezone": "GMT",
            },
        )

    with duckdb.connect(str(CHEMIN_BASE)) as con:
        nb = charger(con, "meteo_points", "read_json(?)", [str(chemin_points)])
        logger.info("raw.meteo_points : %d lignes", nb)
        # filename=true garde le nom du fichier : il indique la région.
        nb = charger(con, "meteo_horaire", "read_json(?, filename = true)",
                     [str(DOSSIER_METEO / "region_*.json")])
        logger.info("raw.meteo_horaire : %d lignes (une par région)", nb)
        nb = charger(con, "meteo_prevision", "read_json(?, filename = true)",
                     [str(DOSSIER_METEO / "prevision_region_*.json")])
        logger.info("raw.meteo_prevision : %d lignes (une par région)", nb)


if __name__ == "__main__":
    main()
