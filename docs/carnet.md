# Carnet de bord

Une section par étape : ce qu'on a fait, pourquoi, ce qu'on aurait pu faire d'autre,
et les questions qu'un recruteur pourrait poser. À relire avant chaque entretien.

---

## Étape 1 — Ingestion des données brutes

### Ce qu'on a fait
- Squelette du projet : Git, environnement virtuel `.venv/`, `pyproject.toml`, code dans `src/`.
- Script [`eco2mix.py`](../src/conso_elec/ingestion/eco2mix.py) qui :
  1. télécharge deux jeux de données RTE (historique depuis 2012 + temps réel) au format Parquet ;
  2. **vérifie** que chaque fichier est complet et contient les colonnes attendues ;
  3. le charge **tel quel** dans DuckDB, dans le schéma `raw`.
- 4 tests automatiques (`pytest`), qui n'utilisent pas internet.

### Les choix et leur raison

| Choix | Pourquoi | Alternative écartée |
|---|---|---|
| **DuckDB** | Base SQL analytique dans un simple fichier, sans serveur. Très rapide sur des agrégations. Tourne partout (ordinateur, GitHub Actions). | PostgreSQL : il faut un serveur (ou Docker). Plus adapté à une appli avec beaucoup d'écritures concurrentes, pas à de l'analyse. |
| **Format Parquet** | Format en colonnes, compressé et **typé** (une date reste une date). ~20 Mo pour 14 ans de données. | CSV : plus lourd, pas typé, problèmes de séparateurs et d'encodage. |
| **ELT et non ETL** | On charge d'abord (*Load*), on transforme ensuite (*Transform*) dans la base. La donnée brute est conservée, on peut refaire les transformations. | ETL : nettoyer avant de charger. Si on se trompe dans le nettoyage, l'original est perdu. |
| **Rechargement complet** | Les données sont petites : tout recharger est simple et ne crée jamais de doublon. | Chargement incrémental (seulement le nouveau) : utile quand les volumes sont gros, mais plus complexe (gérer les reprises, les mises à jour). |
| **Fichier `.part` puis renommage** | Un téléchargement coupé ne remplace jamais un bon fichier. *Vécu pendant le projet : un premier téléchargement s'est arrêté à 2,6 Mo sur 18.* | Écrire directement : risque de fichier corrompu. |
| **Vérification avant chargement** | Échouer tôt et clairement plutôt que charger des données fausses en silence. | Ne rien vérifier. |
| **Tests sans réseau** | Rapides et fiables : ils testent notre code, pas la disponibilité de l'API. | Tester contre l'API réelle : lent, échoue de façon aléatoire. |

### Ce que l'exploration a révélé (à corriger à l'étape 2)
1. **Pas de temps 15 min / 30 min** : une ligne toutes les 15 min, mais la consommation n'est mesurée que toutes les 30 min → la moitié des lignes a une consommation vide.
2. **Changement d'heure de mars** : 60 horodatages en double. L'heure locale 02:xx n'existe pas ce jour-là, mais la source contient quand même des lignes « 02:xx » qui tombent sur la même heure UTC que « 03:xx ».
3. **Changement d'heure d'octobre** : un trou d'1 h 30 chaque année. L'heure 02:00–03:00 a lieu deux fois, la source ne la garde qu'une fois.
4. **Valeur `"ND"`** (non disponible) dans une colonne numérique → la colonne entière est stockée comme texte.
5. Deux natures de données : « définitives » (jusqu'à fin 2025) et « consolidées » (2026). Le temps réel prend le relais **exactement** là où l'historique s'arrête (31/08/2026 22:00 UTC) : pas de trou, pas de chevauchement.
6. Le temps réel contient des lignes **dans le futur** (jusqu'au lendemain soir) : la consommation y est vide, mais la prévision RTE est déjà remplie. C'est la prévision officielle que notre modèle devra battre.

### Résultat
- `raw.eco2mix_cons_def` : 514 272 lignes (2012 → août 2026)
- `raw.eco2mix_tr` : 9 120 lignes (septembre 2026 → demain)
- Durée de l'ingestion : ~4 min, presque entièrement le temps que le serveur RTE génère l'export.

### Questions d'entretien possibles
- **« Pourquoi garder les données brutes sans les nettoyer ? »**
  → Traçabilité et rejouabilité. Si je découvre une erreur dans mon nettoyage, je le corrige et je relance la transformation, sans retélécharger. C'est le principe de la couche *raw* / *bronze* d'une architecture en couches (bronze → silver → gold, ou raw → staging → marts).
- **« Pourquoi toujours travailler en UTC ? »**
  → L'heure locale française n'est pas continue (changements d'heure). En UTC, chaque instant est unique et les écarts entre deux mesures sont toujours égaux. On convertit en heure locale seulement pour l'affichage.
- **« Que se passe-t-il si l'API est en panne ? »**
  → `raise_for_status()` lève une erreur, le script s'arrête avec un message clair, et la base garde la version précédente (on ne remplace la table qu'avec un fichier vérifié).
- **« Ton pipeline passe-t-il à l'échelle ? »**
  → Pas besoin aujourd'hui (20 Mo). Si le volume explosait, je passerais à un chargement incrémental par date, et éventuellement à un entrepôt cloud (BigQuery, Snowflake). Savoir dire « ce n'était pas nécessaire ici, et voici ce que je ferais » est une bonne réponse.
