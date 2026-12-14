# Reprise du travail (branche `android`)

À lire avec `CLAUDE.md`. L'interface `web/` vient d'être refaite (cinq onglets) et vérifiée avec de vrais clics. Quatre demandes
restent à faire, puis l'application Android. À supprimer quand tout est fini.

## Démarrer

```bash
uv sync && uv run pytest -q                                          # 262 tests au départ
COACH_DATA_DIR=data-demo uv run python scripts/demo_data.py          # 2 athlètes fictifs, plus de 10 minutes
COACH_DATA_DIR=data-demo uv run coach app --no-browser               # http://localhost:8501
```

Chaque écran modifié se vérifie avec de vrais clics et de la vraie saisie (Playwright), en clair, en sombre, à 390 px et pour un athlète
sans données. Un test de l'API ne suffit pas : un gestionnaire de clic a déjà rendu tous les formulaires muets sans qu'aucun
test échoue.

## 1. Nombre de séances par semaine, et jours sans importance

Constat : `plan_builder.Params` n'a que `run_days`. Le nombre de séances est la longueur de cette liste, identique de la première à la
dernière semaine ; seul le volume progresse.

À faire :
- deux réglages visibles dans « Nouveau plan » : séances par semaine **au début** et **en fin de préparation** (par exemple 4 puis 6), avec
  une montée progressive ; la semaine allégée et l'affûtage peuvent en avoir moins ;
- « Peu importe les jours » par défaut : l'app place les séances (séances dures espacées, sortie longue le week-end). Choisir ses jours
  devient une option ;
- le volume au plus fort suit le nombre de séances, et aucun footing ne devient ridicule (voir le plancher dans `_week`) ;
- le même réglage sur un plan en cours (`plan_ops.change_days`, fenêtre « Mes jours »), sans toucher aux jours passés ni à la course ;
- `_week`, `_race_week`, `_run_walk_week`, `overview`, `generator_defaults`, `draft_params` et `generator.js` lisent `run_days`. Les brouillons
  déjà enregistrés n'ont pas les nouveaux champs : garder leur lecture.

## 2. Séances types et VMA

Constat : `workouts.CATALOG` contient déjà les pourcentages (`lo`, `hi` en % de VMA pour `intensity="vma"`), jamais affichés. Changer la VMA dans
l'écran ne change que les séances « vma » : seuil et allure objectif gardent leurs propres allures.

À faire :
- afficher le % de VMA de **chaque** séance, calculé depuis l'allure pour le seuil et l'allure objectif ; aussi dans le détail d'une séance du
  plan ;
- revoir la difficulté du catalogue : comparer chaque ligne à `metrics.progress.rep_vma_fraction`, et compter le total de temps rapide avec la
  récupération. Candidats à adoucir ou à justifier : 10 × 400 m à 100-105 % avec 75 s, 6 × 1000 m à 95-98 % avec 2 min. Citer les repères
  retenus, ne rien inventer ;
- expliquer dans l'écran la différence entre VMA de test progressif et VMA tenue en fractionné : la première sort plus haute, donc des
  séances calculées dessus sont plus dures. La règle du projet reste : jamais de VMA de test progressif pour les allures, sauf si l'athlète
  la saisit lui-même dans cet écran ;
- proposer un réglage simple de difficulté (plus facile, normal, plus dur) pour une séance.

## 3. Une séance type hors plan

Constat : sans plan, `library.js` (`use`) n'affiche qu'une phrase. Le serveur COROS officiel propose deux outils :
- `createSingleWorkout({course})` : enregistre dans la bibliothèque, sans date ;
- `createScheduledWorkout({date: "AAAAMMJJ", course})` : pose la séance sur un jour, d'aujourd'hui à 90 jours.

Les deux refusent `dayNo`, exigent `courseName` et `courseDescription`, et n'acceptent que 20 répétitions par groupe.

À faire :
- trois actions claires sur une séance type : « Mettre dans mon calendrier » (même sans plan), « Programmer sur COROS », « Garder dans ma
  bibliothèque COROS » ;
- séances libres stockées à part du plan (elles survivent à un changement de plan), visibles dans Aujourd'hui et Plan, modifiables et
  supprimables ;
- réutiliser `pe.to_coros` (sans `dayNo`) et `pe.validate`. Tester avec un faux client comme les tests existants. Confirmer avant d'envoyer, et ne
  jamais envoyer deux fois la même séance ;
- dire dans l'écran qu'une séance déjà programmée se retire depuis l'app COROS : le serveur ne sait pas l'enlever.

## 4. Respect du plan

Constat : **la date est le seul critère.** `sync.analyze` prend la première séance prévue ce jour-là et `verdict.judge` note la sortie contre elle.
Un footing quelconque, un jour où un footing était prévu, reçoit donc une bonne note par hasard. `_other_session` écarte seulement les séances
dures très loin des allures ; cela ne suffit pas.

À faire :
- une note seulement si la sortie ressemble vraiment à la séance prévue : même famille, distance proche, structure proche pour les
  répétitions. Sinon aucune note ni comparaison, et jamais de phrase du type « au lieu de … prévus » ;
- un interrupteur **par plan** : suivre ou non le respect du plan. Désactivé, plus aucune note, aucun écart, aucune séance « manquée », aucune
  alerte ni bilan qui s'y réfère ;
- pouvoir déclarer un plan « abandonné », y compris un plan terminé et un plan venu de COROS. Les jours du plan n'ont pas d'identifiant de plan en
  base : garder l'historique des plans avec leurs dates ;
- par défaut, un plan passé très peu suivi ne note rien tant que l'athlète ne l'a pas demandé ;
- afficher d'où vient la note (« comparée à : … ») ;
- relever `sync.ANALYSIS` pour que les anciennes séances soient relues.

## 5. Application Android (après les quatre points)

But : la même app, autonome sur le téléphone, sur le modèle du dépôt public `JulesGourio/patrimoine` (Kotlin, Compose, moteur Python embarqué
avec Chaquopy).

- Fait mais **jamais compilé** : `engine/`, `work/`, `widget/`, `ui/theme/`, `ui/components/`, Gradle, manifeste. Côté Python : `coach/mobile.py`,
  `coach/transfer.py`, `coach/vault.py`, `coach/notify.py`, `coach/sources/coros_light.py`.
- `ui/MainActivity.kt` et `ui/Routes.kt` sont encore ceux de Patrimoine : à réécrire avec les cinq onglets du web.
- Reste : les écrans, les formulaires et panneaux, la connexion COROS par WebView, les captures, la CI, le script de déploiement, la
  documentation.
- L'ancienne branche `claude/blissful-dirac-24lxt7` contient un `WebAuth.kt` réutilisable. Ne jamais reprendre son keystore.

## Règles

- Dépôt public : aucune donnée personnelle, aucun secret, dans le code, les captures ou les messages de commit.
- Commits réguliers et poussés sur une branche ; pas de fusion dans `main` sans accord.
