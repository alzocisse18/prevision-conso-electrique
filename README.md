# Prévision de la consommation électrique française

[![Tests](https://github.com/alzocisse18/prevision-conso-electrique/actions/workflows/ci.yml/badge.svg)](https://github.com/alzocisse18/prevision-conso-electrique/actions/workflows/ci.yml)
[![Pipeline quotidien](https://github.com/alzocisse18/prevision-conso-electrique/actions/workflows/pipeline.yml/badge.svg)](https://github.com/alzocisse18/prevision-conso-electrique/actions/workflows/pipeline.yml)

Pipeline de données de bout en bout, mis à jour automatiquement chaque matin :
ingestion des données publiques de RTE et de la météo, transformation et tests de qualité avec dbt,
analyse, et **modèle de prévision de la consommation du lendemain, comparé à la prévision officielle de RTE**.

**📊 Tableau de bord en ligne : [alzocisse18.github.io/prevision-conso-electrique](https://alzocisse18.github.io/prevision-conso-electrique/)**

| | |
|---|---|
| **Données** | 261 000 demi-heures de consommation (2012 → aujourd'hui), température horaire de 12 régions |
| **Stack** | Python · DuckDB · dbt · scikit-learn · pandas · matplotlib · GitHub Actions · GitHub Pages |
| **Qualité** | 26 tests de données dbt (unicité, complétude, plausibilité) à chaque exécution + 13 tests pytest à chaque push |
| **Modèle** | 2,3 % d'erreur moyenne sur 17 mois de test, au niveau de RTE (2,5 %) |

## Architecture

```
 Sources (sans clé d'API)          Ingestion (Python)       Transformation (dbt, DuckDB)            Sorties
 ────────────────────────          ──────────────────       ────────────────────────────            ───────
 RTE éCO2mix (ODRÉ)        ─┐                               raw ──► staging ──► marts               Notebook d'analyse
 Open-Meteo (archives      ─┼──►  téléchargement vérifié ──►  copie     nettoyage   fct_conso_enrichie ──►  Modèle de prévision
   + prévisions)            │     et atomique               fidèle    doublons,   (conso + météo           (scikit-learn)
 geo.api.gouv.fr           ─┤                                         heure d'été  + calendrier)       ──►  Tableau de bord
 calendrier.api.gouv.fr    ─┘                                                                               (GitHub Pages)
                                 └──────────── orchestré chaque matin par GitHub Actions ────────────┘
```

## Résultats

### 1. La température pilote la consommation
![Thermosensibilité](docs/figures/01_thermosensibilite.png)

Sous 15,5 °C, **chaque degré en moins ajoute 2,0 GW** de consommation (jours ouvrés 2023-2025, R² = 0,92) :
c'est l'effet du chauffage électrique, très répandu en France.

### 2. Depuis fin 2022, une sobriété durable, météo neutralisée
![Correction climatique](docs/figures/02_sobriete_correction_climatique.png)

Un modèle appris sur 2014-2019 donne la consommation *attendue* avec la météo réelle de chaque jour.
Depuis la crise énergétique, la consommation réelle reste **5 à 7 % en dessous** : la baisse n'est
pas due à des hivers doux, c'est un changement de comportement.

### 3. Une journée type
![Profil journalier](docs/figures/03_profil_journalier.png)

En hiver, la pointe tombe à **19 h 30** ; en été, en début d'après-midi.
Analyse complète, méthode et limites : [analyses/01_analyse_consommation.ipynb](analyses/01_analyse_consommation.ipynb).

### 4. Prévoir le lendemain : au niveau de RTE

Modèle de *gradient boosting* (scikit-learn) qui prévoit chaque demi-heure du lendemain à partir
du calendrier, de la température et de la consommation des jours précédents (J-2 et J-7 uniquement :
la veille n'est pas entièrement connue au moment de prévoir).
Évaluation sur une période **jamais vue à l'entraînement** (juillet 2025 → décembre 2026, 25 000 demi-heures) :

| Méthode | Erreur moyenne (MAPE) | Erreur moyenne (MAE) |
|---|---|---|
| Méthode naïve « comme il y a 7 jours » | 5,97 % | 3,15 GW |
| **Prévision officielle de RTE (J-1)** | **2,48 %** | **1,23 GW** |
| Modèle, météo observée | 2,26 % | 1,14 GW |
| **Modèle, erreur météo de 1 °C simulée** | **2,59 %** | **1,31 GW** |

> ⚠️ **Lecture honnête.** Sur la période de test, le modèle dispose de la température *observée*, alors que RTE
> prévoit la veille avec des *prévisions* météo. Pour corriger cet avantage, on simule une erreur de prévision
> de 1 °C par jour : le modèle est alors **au niveau de RTE (2,6 % contre 2,5 %)**, et divise par plus de deux
> l'erreur de la méthode naïve.

![Erreur mensuelle](docs/figures/05_erreur_mensuelle.png)
![Semaine la plus froide](docs/figures/04_prevision_semaine_froide.png)

**Limite principale identifiée** : le modèle surestime la consommation pendant les fêtes de fin d'année
(il ne connaît pas les vacances scolaires). Piste : ajouter les vacances scolaires comme variable.

## Choix techniques

Les décisions (et les alternatives écartées) et les problèmes de qualité rencontrés dans les données
sont documentés dans [docs/choix_techniques.md](docs/choix_techniques.md). Quelques exemples :
- **Changements d'heure** : la source contient des doublons en mars (parfois avec des valeurs contradictoires)
  et des trous en octobre. Règle de dédoublonnage justifiée, tout est stocké en UTC.
- **Température France** reconstruite : moyenne de 12 régions pondérée par la population (calculée depuis
  les données officielles, aucun poids saisi à la main).
- **Pas de fuite de données** dans le modèle : seules les informations disponibles au moment de prévoir sont utilisées.

## Lancer le projet

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .

python -m conso_elec.pipeline   # tout le pipeline : ingestion, dbt build, modèle, tableau de bord (~10 min)
pytest                          # tests du code Python
```

Étapes séparées :

```bash
python -m conso_elec.ingestion.eco2mix        # données RTE (~4 min)
python -m conso_elec.ingestion.meteo          # température par région, historique + prévisions (~3 min)
python -m conso_elec.ingestion.jours_feries   # jours fériés
cd transform && dbt build && cd ..            # nettoie, fusionne et teste (dbt)
python -m conso_elec.modele.entrainer         # évalue le modèle et prévoit les prochaines heures
python -m conso_elec.tableau_de_bord          # génère site/index.html
python -m conso_elec.explorer                 # (optionnel) explorer la base dans le navigateur
jupyter nbconvert --to notebook --execute --inplace analyses/01_analyse_consommation.ipynb
```

## Structure

```
src/conso_elec/
  ingestion/       téléchargement et chargement des sources (couche raw)
  modele/          variables explicatives, entraînement, évaluation, prévision
  pipeline.py      orchestre toutes les étapes
  tableau_de_bord.py
transform/         projet dbt : staging, marts, tests de qualité
analyses/          notebook d'analyse
tests/             tests pytest
.github/workflows/ tests à chaque push, pipeline quotidien + publication du tableau de bord
```

## Sources de données (publiques, sans clé d'API)
- [RTE éCO2mix](https://odre.opendatasoft.com/explore/dataset/eco2mix-national-cons-def/) : consommation, production par filière et prévisions, au pas de 15/30 minutes depuis 2012.
- [Open-Meteo](https://open-meteo.com/) : température horaire (archives et prévisions), un point par région.
- [geo.api.gouv.fr](https://geo.api.gouv.fr/) : population des communes (pondération de la température).
- [calendrier.api.gouv.fr](https://calendrier.api.gouv.fr/) : jours fériés de métropole.

## Pistes d'amélioration
- Vacances scolaires comme variable (erreur concentrée sur les fêtes).
- Évaluer avec les prévisions météo réellement disponibles la veille (archives de prévisions) plutôt qu'une erreur simulée.
- Intervalles de prévision (régression quantile) pour quantifier l'incertitude.
- Consommation régionale (éCO2mix régional) pour pondérer la température par la consommation.

## Contact

**Alassane Cisse** — Étudiant en Master 1 Data à [Aivancity](https://www.aivancity.ai/) (Paris),
en recherche de **stage ou d'alternance en data engineering / data science**.

- Rythme en alternance : 1 semaine en cours, 3 semaines en entreprise
- Disponibilité : immédiate
- Autre projet : [API des prix immobiliers](https://github.com/alzocisse18/prix-immobilier-api) (PostgreSQL, FastAPI, Docker)
- ✉️ [alzocisse18@gmail.com](mailto:alzocisse18@gmail.com)
- 💼 [linkedin.com/in/alassane-cissé](https://www.linkedin.com/in/alassane-ciss%C3%A9)
