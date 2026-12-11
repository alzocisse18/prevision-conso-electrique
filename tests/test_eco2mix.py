"""Tests de l'ingestion éCO2mix.

Ces tests n'appellent PAS l'API : ils fabriquent de petits fichiers Parquet
locaux. Un test qui dépend d'internet est lent et peut échouer pour une
raison qui n'a rien à voir avec notre code.
"""

import duckdb
import pytest

from conso_elec.ingestion.commun import charger
from conso_elec.ingestion.eco2mix import verifier_parquet


def creer_parquet(chemin, requete_select):
    """Écrit le résultat d'un SELECT dans un fichier Parquet."""
    duckdb.execute(f"COPY ({requete_select}) TO '{chemin}' (FORMAT parquet)")
    return chemin


@pytest.fixture
def parquet_valide(tmp_path):
    return creer_parquet(
        tmp_path / "ok.parquet",
        "SELECT TIMESTAMPTZ '2024-01-01 00:00:00+00' AS date_heure, "
        "60000 AS consommation, 61000 AS prevision_j1",
    )


def test_fichier_valide(parquet_valide):
    assert verifier_parquet(parquet_valide) == 1


def test_fichier_tronque_est_refuse(parquet_valide, tmp_path):
    # On simule un téléchargement interrompu : on garde la moitié des octets.
    contenu = parquet_valide.read_bytes()
    tronque = tmp_path / "tronque.parquet"
    tronque.write_bytes(contenu[: len(contenu) // 2])

    with pytest.raises(ValueError, match="illisible"):
        verifier_parquet(tronque)


def test_colonne_manquante_est_refusee(tmp_path):
    chemin = creer_parquet(tmp_path / "incomplet.parquet", "SELECT 1 AS consommation")
    with pytest.raises(ValueError, match="manquantes"):
        verifier_parquet(chemin)


def test_chargement_remplace_sans_doublon(parquet_valide):
    con = duckdb.connect()  # base en mémoire, jetée à la fin du test
    charger(con, "essai", "read_parquet(?)", [str(parquet_valide)])
    # Relancer l'ingestion ne doit pas dupliquer les lignes.
    assert charger(con, "essai", "read_parquet(?)", [str(parquet_valide)]) == 1


def test_fichier_recent_est_reutilise(parquet_valide):
    from conso_elec.ingestion.eco2mix import est_a_jour
    assert est_a_jour(parquet_valide, age_max_s=3600)


def test_fichier_trop_vieux_ou_absent_est_retelecharge(parquet_valide, tmp_path):
    import os
    from conso_elec.ingestion.eco2mix import est_a_jour
    vieux = os.path.getmtime(parquet_valide) - 8 * 24 * 3600
    os.utime(parquet_valide, (vieux, vieux))
    assert not est_a_jour(parquet_valide, age_max_s=7 * 24 * 3600)
    assert not est_a_jour(tmp_path / "absent.parquet", age_max_s=3600)
