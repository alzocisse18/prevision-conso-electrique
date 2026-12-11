# Choix techniques et qualité des données

## Architecture

Approche **ELT** en couches : les données sont chargées telles quelles (`raw`),
puis nettoyées et transformées dans la base. La couche brute n'est jamais modifiée,
ce qui permet de rejouer les transformations sans retélécharger.

```
API ODRÉ (Parquet) ──► data/raw/*.parquet ──► DuckDB : raw.* ──► staging.* ──► marts.*
                                                 (Python)        (dbt)        (dbt)
```

| Couche | Contenu | Matérialisation |
|---|---|---|
| `raw` | Copie fidèle de la source, jamais modifiée | Tables (chargées par Python) |
| `staging` | Une vue nettoyée par source : pas de 30 min, doublons supprimés, types corrigés, colonnes renommées avec leur unité | Vues |
| `marts` | `fct_conso_demi_heure` : série unique 2012 → J+1, une ligne par demi-heure<br>`fct_temperature_france` : température France horaire<br>`fct_conso_enrichie` : consommation + température + calendrier, table d'analyse | Tables |

## Décisions

| Décision | Raison | Alternative écartée |
|---|---|---|
| **DuckDB** | Base analytique embarquée, sans serveur, rapide sur les agrégations ; s'exécute à l'identique en local et en CI. | PostgreSQL : nécessite un serveur, conçu pour des charges transactionnelles plutôt qu'analytiques. |
| **Parquet** | Format colonnaire, compressé et typé : ~20 Mo pour 14 ans de données au pas de 15 min. | CSV : plus volumineux, non typé. |
| **Rechargement complet** | Volume faible : un rechargement complet est simple et idempotent (pas de doublon possible). | Chargement incrémental : pertinent à plus fort volume, au prix d'une gestion des reprises. |
| **Écriture atomique** (`.part` puis renommage) | Un téléchargement interrompu ne remplace jamais un fichier valide. Cas rencontré : export tronqué à 2,6 Mo sur 18,8 Mo. | Écriture directe. |
| **Validation avant chargement** | Le fichier est rejeté s'il est illisible, vide ou s'il manque une colonne attendue. | Chargement sans contrôle. |
| **Horodatages en UTC** | L'heure locale n'est pas continue (changements d'heure) ; l'UTC garantit des pas de temps réguliers. | Heure locale. |
| **dbt** pour les transformations | SQL versionné et testé, dépendances entre modèles résolues automatiquement, documentation et lignage générés. | Transformations en pandas : moins lisibles, non testées, à réexécuter à la main dans le bon ordre. |
| **Nettoyage commun dans une macro** | Les deux sources ont le même format : la logique est écrite une fois (`macros/nettoyer_eco2mix.sql`). | Copier le même SQL dans deux modèles. |
| **Fusion par priorité** | Pour un même instant, la donnée vérifiée par RTE l'emporte sur le temps réel. | Moyenne ou dernière valeur reçue. |
| **Tests de qualité dbt** | Unicité et non-nullité de la clé, valeurs autorisées, consommation plausible, absence de trou anormal, température plausible et présente : 26 tests exécutés à chaque `dbt build`. | Contrôles manuels ponctuels. |
| **« Futur » défini par le temps** (`est_futur` = instant postérieur au téléchargement) | Une première version déduisait le futur de l'absence de consommation : un trou dans le passé passait alors pour une prévision, et le test de complétude ne pouvait pas échouer (test circulaire). | Déduire le statut de la donnée elle-même. |
| **Seuils d'alerte sur les tests** (`warn_if` / `error_if`) | Quelques valeurs manquantes à la source ne doivent pas bloquer le pipeline, mais une panne réelle (> 10 trous) doit le bloquer. | Tout bloquer (pipeline fragile) ou tout ignorer (pannes invisibles). |
| **Tests sans accès réseau** | Rapides et déterministes : ils testent le code, pas la disponibilité de l'API. | Tests contre l'API réelle. |

## Température France

RTE ne publie pas de température nationale : elle est reconstruite.

- **12 points**, un par région de France continentale (périmètre d'éCO2mix : ni Corse, ni outre-mer).
- Point de mesure = **commune la plus peuplée** de la région (geo.api.gouv.fr), température horaire Open-Meteo.
- **Moyenne pondérée par la population régionale**, calculée à partir des données officielles (aucun poids saisi à la main) : Île-de-France 18,9 %, Auvergne-Rhône-Alpes 12,5 %, … Centre-Val de Loire 3,9 %.
- Une heure n'est retenue que si les 12 régions sont présentes, pour ne pas biaiser la moyenne.

Limites connues : un seul point par région (le climat varie au sein d'une région) ; la commune la plus peuplée n'est pas toujours le centre de l'agglomération principale (Normandie : Le Havre plutôt que Rouen) ; pondération par la population et non par la consommation réelle, faute de donnée régionale de consommation dans ce projet.

Vérification : corrélation température / consommation de **−0,63** ; en moyenne 2023-2025, janvier à 5 °C → 65 GW, août à 21 °C → 42 GW.

## Qualité des données — constats sur la source éCO2mix

| # | Constat | Cause | Traitement |
|---|---|---|---|
| 1 | Historique : une ligne toutes les 15 min, consommation renseignée une ligne sur deux. Temps réel : consommation toutes les 15 min | Pas de publication différent selon la source | ✅ Seuls les points :00 et :30 sont conservés (pas commun) |
| 2 | 60 lignes en double fin mars (30 instants), avec des valeurs **différentes** pour 11 d'entre eux | Passage à l'heure d'été : des lignes « 02:xx » (heure locale inexistante) tombent sur le même instant UTC que « 03:xx » | ✅ On garde la ligne dont l'heure affichée correspond à l'heure réelle à Paris |
| 3 | Trou d'1 h 30 chaque fin octobre (15 occurrences) | Passage à l'heure d'hiver : l'heure 02:00–03:00 survient deux fois mais n'est enregistrée qu'une fois | ✅ Laissé vide (pas de valeur inventée) ; toléré et surveillé par un test |
| 4 | Valeur `"ND"` dans des colonnes numériques | « Non disponible » ; la colonne est typée texte | ✅ `try_cast` : converti en `NULL` |
| 5 | Lignes futures dans le flux temps réel | Contiennent la prévision RTE du lendemain, sans consommation | ✅ Conservées, marquées `est_futur` (instant postérieur au téléchargement) |
| 6 | Consommation absente le 01/01/2026 00:00 (heure de Paris), première demi-heure des données consolidées | Valeur jamais publiée par RTE | ⚠️ Laissée vide ; détectée par le test `assert_conso_presente` (avertissement à partir d'1 trou, blocage au-delà de 10) |

Les deux sources se raccordent sans trou ni chevauchement : l'historique s'arrête au
31/08/2026 21:45 UTC, le temps réel commence au 31/08/2026 22:00 UTC.

## Volumétrie (décembre 2026)

| Table | Lignes | Période |
|---|---|---|
| `raw.eco2mix_cons_def` | 514 272 | 2012 → août 2026 |
| `raw.eco2mix_tr` | 9 120 | septembre 2026 → J+1 |
| `marts.fct_conso_demi_heure` | 261 666 | 2012 → J+1, une ligne par demi-heure |

Consommation observée : de 29 GW (nuit d'été) à 102 GW (record du 8 février 2012).

## Modèle de prévision

| Décision | Raison | Alternative écartée |
|---|---|---|
| **Gradient boosting** (`HistGradientBoostingRegressor`, scikit-learn) | Capte seul les effets non linéaires (seuil de chauffage) et les interactions (froid × heure de la journée) ; rapide sur 160 000 lignes. | Régression linéaire : il faudrait construire chaque interaction à la main. LightGBM : même famille d'algorithmes, mais demande une bibliothèque système (OpenMP) sur macOS. |
| **Uniquement des informations connues la veille** : calendrier, température, consommation à J-2 et J-7 | La consommation de la veille n'est pas entièrement connue au moment de prévoir : l'utiliser serait une fuite de données qui gonflerait les scores. | Consommation J-1. |
| **Retards calculés par date, pas par position** | La série a des trous (passage à l'heure d'hiver) : « 96 lignes avant » n'est pas toujours « 2 jours avant ». Testé dans `tests/test_variables.py`. | `shift(96)`. |
| **Découpage temporel** : entraînement 2016 → juin 2025, test juillet 2025 → aujourd'hui | Un découpage aléatoire mélangerait passé et futur et surestimerait la performance. | Validation croisée aléatoire. |
| **Comparaison à deux références** : RTE (J-1) et méthode naïve (J-7) | Un score seul ne veut rien dire ; il faut savoir s'il est bon par rapport à l'existant. | Score seul. |
| **Erreur météo simulée** (1 °C par jour) | Le test utilise la température observée, alors que RTE dispose seulement d'une prévision : on mesure l'effet de cet avantage au lieu de l'ignorer. | Comparer sans correction. |
| **Importance par permutation** | Mesure de combien l'erreur augmente quand on brouille une variable : interprétable en GW. | Importance interne aux arbres, biaisée vers les variables à nombreuses valeurs. |

Résultats (test juillet 2025 → décembre 2026) : modèle 2,26 % (2,59 % avec erreur météo simulée),
RTE 2,48 %, naïf 5,97 %. Variables les plus utiles : consommation J-2 et J-7, jour de la semaine,
température moyenne sur 24 h, heure. Détail : [resultats_modele.json](resultats_modele.json).

## Automatisation

- **`.github/workflows/ci.yml`** : à chaque push, tests pytest et vérification du projet dbt (`dbt parse`).
- **`.github/workflows/pipeline.yml`** : chaque matin à 6 h 30 UTC, pipeline complet (`python -m conso_elec.pipeline`) puis publication du tableau de bord sur GitHub Pages. Un test dbt en erreur arrête le pipeline : le tableau de bord n'est jamais publié avec des données fausses.
- Les données ne sont pas versionnées : chaque exécution repart des sources (reproductible, idempotent).
