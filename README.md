# Prévision de la consommation électrique française

Pipeline de données de bout en bout : ingestion des données publiques de RTE,
transformation, analyse, et modèle de prévision de la consommation du lendemain,
comparé à la prévision officielle de RTE.

> 🚧 Projet en cours de construction. Choix techniques et qualité des données : [docs/choix_techniques.md](docs/choix_techniques.md).

## Sources de données (publiques, sans clé d'API)
- [RTE éCO2mix](https://odre.opendatasoft.com/explore/dataset/eco2mix-national-cons-def/) : consommation, production par filière et prévisions, au pas de 15/30 minutes depuis 2012.
- [Open-Meteo](https://open-meteo.com/) : température horaire depuis 2012, un point par région.
- [geo.api.gouv.fr](https://geo.api.gouv.fr/) : population des communes (pondération de la température).
- [calendrier.api.gouv.fr](https://calendrier.api.gouv.fr/) : jours fériés de métropole.

## Lancer le projet

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .                          # installe le projet en mode éditable

python -m conso_elec.ingestion.eco2mix        # 1. données RTE (~4 min)
python -m conso_elec.ingestion.meteo          #    température par région (~3 min)
python -m conso_elec.ingestion.jours_feries   #    jours fériés
cd transform && dbt build && cd ..       # 2. nettoie, fusionne et teste (dbt)
pytest                                   # tests du code Python
python -m conso_elec.explorer            # (optionnel) explorer la base dans le navigateur
```

## Avancement
- [x] Étape 1 — Ingestion des données brutes dans DuckDB
- [x] Étape 2 — Transformation (nettoyage, changements d'heure) avec dbt
- [x] Étape 2 bis — Météo (température France pondérée) et jours fériés
- [ ] Étape 3 — Analyses
- [ ] Étape 4 — Modèle de prévision
- [ ] Étape 5 — Dashboard et mise à jour automatique
