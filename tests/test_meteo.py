"""Tests de la construction des points de mesure météo (sans appel réseau)."""

import pytest

from conso_elec.ingestion.meteo import choisir_point, est_region_continentale


@pytest.mark.parametrize(
    "code, attendu",
    [
        ("11", True),   # Île-de-France
        ("93", True),   # Provence-Alpes-Côte d'Azur
        ("94", False),  # Corse : hors périmètre éCO2mix national
        ("01", False),  # Guadeloupe
        ("06", False),  # Mayotte
    ],
)
def test_region_continentale(code, attendu):
    assert est_region_continentale(code) is attendu


def test_choisir_point_prend_la_commune_la_plus_peuplee():
    communes = [
        {"nom": "Petiteville", "population": 1_000, "centre": {"coordinates": [1.0, 45.0]}},
        {"nom": "Grandeville", "population": 50_000, "centre": {"coordinates": [2.0, 46.0]}},
        # Certaines communes n'ont pas de population renseignée : ne doit pas planter.
        {"nom": "Sanspop", "population": None, "centre": {"coordinates": [3.0, 47.0]}},
    ]
    point = choisir_point(communes)

    assert point["ville"] == "Grandeville"
    # GeoJSON donne [longitude, latitude] : vérifie qu'on ne les a pas inversées.
    assert (point["latitude"], point["longitude"]) == (46.0, 2.0)
    assert point["population_region"] == 51_000
