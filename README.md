# Prévision de la consommation électrique française

Pipeline de données de bout en bout : ingestion des données publiques de RTE,
transformation, analyse, et modèle de prévision de la consommation du lendemain,
comparé à la prévision officielle de RTE.

> 🚧 Projet en cours de construction. Choix techniques et qualité des données : [docs/choix_techniques.md](docs/choix_techniques.md).

## Résultats

### La température pilote la consommation
![Thermosensibilité](docs/figures/01_thermosensibilite.png)

Sous 15,5 °C, **chaque degré en moins ajoute 2,0 GW** de consommation (jours ouvrés 2023-2025, R² = 0,92) :
c'est l'effet du chauffage électrique, très répandu en France.

### Depuis fin 2022, une sobriété durable, météo neutralisée
![Correction climatique](docs/figures/02_sobriete_correction_climatique.png)

Un modèle appris sur 2014-2019 donne la consommation *attendue* avec la météo réelle de chaque jour.
Depuis la crise énergétique, la consommation réelle reste **5 à 7 % en dessous** : la baisse n'est
pas due à des hivers doux, c'est un changement de comportement.

### Une journée type
![Profil journalier](docs/figures/03_profil_journalier.png)

En hiver, la pointe tombe à **19 h 30** ; en été, en début d'après-midi.

Analyse complète, méthode et limites : [analyses/01_analyse_consommation.ipynb](analyses/01_analyse_consommation.ipynb).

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
jupyter nbconvert --to notebook --execute --inplace analyses/01_analyse_consommation.ipynb   # régénère l'analyse et les graphiques
```

## Avancement
- [x] Étape 1 — Ingestion des données brutes dans DuckDB
- [x] Étape 2 — Transformation (nettoyage, changements d'heure) avec dbt
- [x] Étape 2 bis — Météo (température France pondérée) et jours fériés
- [x] Étape 3 — Analyses (thermosensibilité, correction climatique, profils)
- [ ] Étape 4 — Modèle de prévision
- [ ] Étape 5 — Dashboard et mise à jour automatique
