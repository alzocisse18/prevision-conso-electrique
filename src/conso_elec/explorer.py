"""Ouvre l'interface graphique de DuckDB sur la base du projet.

Lancement :  python -m conso_elec.explorer
Puis aller sur http://localhost:4213 (s'ouvre normalement tout seul).
"""

import duckdb

from conso_elec.ingestion.eco2mix import CHEMIN_BASE


def main() -> None:
    con = duckdb.connect(str(CHEMIN_BASE))
    con.sql("CALL start_ui()")
    print("Interface ouverte sur http://localhost:4213")
    # L'interface vit tant que ce programme tourne : on attend que l'utilisateur ferme.
    input("Appuie sur Entrée pour fermer l'interface (la base sera libérée).")
    con.close()


if __name__ == "__main__":
    main()
