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
| `marts` | `fct_conso_demi_heure` : série unique 2012 → J+1, une ligne par demi-heure | Table |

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
| **Tests de qualité dbt** | Unicité et non-nullité de la clé, valeurs autorisées, consommation plausible, absence de trou anormal : 11 tests exécutés à chaque `dbt build`. | Contrôles manuels ponctuels. |
| **Tests sans accès réseau** | Rapides et déterministes : ils testent le code, pas la disponibilité de l'API. | Tests contre l'API réelle. |

## Qualité des données — constats sur la source éCO2mix

| # | Constat | Cause | Traitement |
|---|---|---|---|
| 1 | Historique : une ligne toutes les 15 min, consommation renseignée une ligne sur deux. Temps réel : consommation toutes les 15 min | Pas de publication différent selon la source | ✅ Seuls les points :00 et :30 sont conservés (pas commun) |
| 2 | 60 lignes en double fin mars (30 instants), avec des valeurs **différentes** pour 11 d'entre eux | Passage à l'heure d'été : des lignes « 02:xx » (heure locale inexistante) tombent sur le même instant UTC que « 03:xx » | ✅ On garde la ligne dont l'heure affichée correspond à l'heure réelle à Paris |
| 3 | Trou d'1 h 30 chaque fin octobre (15 occurrences) | Passage à l'heure d'hiver : l'heure 02:00–03:00 survient deux fois mais n'est enregistrée qu'une fois | ✅ Laissé vide (pas de valeur inventée) ; toléré et surveillé par un test |
| 4 | Valeur `"ND"` dans des colonnes numériques | « Non disponible » ; la colonne est typée texte | ✅ `try_cast` : converti en `NULL` |
| 5 | Lignes futures dans le flux temps réel | Contiennent la prévision RTE du lendemain, sans consommation | ✅ Conservées, marquées `est_prevision_seule` |

Les deux sources se raccordent sans trou ni chevauchement : l'historique s'arrête au
31/08/2026 21:45 UTC, le temps réel commence au 31/08/2026 22:00 UTC.

## Volumétrie (décembre 2026)

| Table | Lignes | Période |
|---|---|---|
| `raw.eco2mix_cons_def` | 514 272 | 2012 → août 2026 |
| `raw.eco2mix_tr` | 9 120 | septembre 2026 → J+1 |
| `marts.fct_conso_demi_heure` | 261 666 | 2012 → J+1, une ligne par demi-heure |

Consommation observée : de 29 GW (nuit d'été) à 102 GW (record du 8 février 2012).
