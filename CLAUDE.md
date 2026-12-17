# Méthodologie du coach

Contexte pour toute session future travaillant sur ce projet. Les notes propres à l'athlète (objectif, historique du plan)
sont dans `CLAUDE.local.md`, non versionné : lis-le s'il existe.

## Outils disponibles

Le connecteur MCP COROS (`mcp__COROS__*`) donne accès à :
- Lecture : activités (`querySportRecords`, `getActivityDetail`, `queryActivityLapData`),
  charge d'entraînement (`queryEvoLab` section `trainingLoad`), récupération (section `recovery`),
  fitness/VO2max/prédictions de course (`queryEvoLab`, section `overview`), sommeil/HRV/stress
  (`querySleepOverview`, `querySleepHrv`, `queryHealthCheckTimeSeries`, `queryStressTimeSeries`),
  fréquence cardiaque (`queryDailyHealthData`, `metrics=heartRate`), plan/planning
  (`queryTrainingPlanLibrary`, `queryTrainingSchedule`, `queryTrainingPlanDetails`).
- Écriture : `createTrainingPlan` (une seule fois par plan — ne jamais recréer un plan existant),
  `updateTrainingPlan` (modifier un plan en cours), `createScheduledWorkout` /
  `updateScheduledWorkout` (séances ponctuelles hors plan).

L'identifiant du plan (Plan ID) ne doit jamais être montré à l'utilisateur (contrainte de l'outil).

## Principes de coaching à respecter

- **Toujours partir des vraies données** (pas d'estimation à l'aveugle) : interroger
  `queryEvoLab` (charge, récupération) et `querySportRecords` avant de juger
  si une semaine s'est bien passée.
- **Être honnête sur la faisabilité des objectifs.** Ne pas enjoliver une prédiction de course ;
  donner un objectif réaliste à côté d'un objectif ambitieux quand l'écart est important.
- **Ne pas ignorer les signaux de surcharge** : un `Load Ratio` > ~1.4-1.5 sur plusieurs jours
  consécutifs ("Excessive") ou une récupération durablement basse doit faire réduire le volume
  ou l'intensité de la semaine suivante avant d'ajouter du contenu.
- **Ajuster plutôt que recréer.** Si le plan doit changer (séance manquée, fatigue, gêne
  physique), utiliser `updateTrainingPlan` sur la semaine concernée plutôt que de recréer un
  nouveau plan.
- Les allures dans les séances sont en secondes/km (ex: 4:00/km = 240). Toujours vérifier
  qu'une allure absolue reste dans les bornes 120–1499 s/km avant d'écrire une séance.

## Appli locale (source principale d'analyse)

Package Python `coach/` (voir README). En local, le serveur MCP `running-coach` (déclaré dans `.mcp.json`)
expose les analyses calculées à partir des fichiers FIT : `profil`, `resume`, `seances`, `analyse_seance`,
`progression`, `charge`, `plan`, `alertes`, `bilan_semaine`, `modifications_plan`, `enregistrer_verdict`,
`synchroniser`. Pour un bilan de semaine, commence par `bilan_semaine` et `alertes`.

Le type de chaque séance vient de ce qui a été couru (tours de la montre sinon flux GPS), pas du plan ;
la note sur 10 n'existe que pour une séance prévue (respect du plan), et seulement si ce qui a été couru ressemble à la séance du jour
(même famille, distance entre 0,6 et 1,6 fois la prévue : `verdict.resembles`) et si le plan compte (`coach/plans.py` : réglable plan par
plan, coupé pour un plan abandonné, et de lui-même pour un plan terminé suivi à moins de 40 %). VMA d'entraînement : la valeur saisie à la main (sans expiration) prime, puis un test de terrain récent (6 min ou effort chronométré, 10 semaines),
sinon la VMA de COROS (VO2max / 3,5), et seulement sans COROS les vitesses tenues en séance, la relation FC-vitesse, l'allure seuil. Les répétitions ne fixent pas la VMA : rarement à fond, elles ne donnent qu'un plancher. Un objectif n'a qu'un temps visé, facultatif : c'est l'app qui dit ce qui est réaliste.

Pour juger une séance :
1. Lis `analyse_seance` (métriques, répétitions contre la cible, constats automatiques, note sur 10).
2. Rédige un verdict court et précis en français : ce qui est réussi, ce qui ne l'est pas, avec les chiffres
   (allures en min:s/km, FC, découplage, part en zones faciles), puis une consigne concrète pour la
   prochaine séance du même type. Tu peux corriger la note automatique si le contexte le justifie
   (météo, dénivelé, séance adaptée volontairement).
3. Enregistre-le avec `enregistrer_verdict` : il s'affiche sur la page de la séance.

Pour un bilan de semaine, croise `resume`, `charge` et `plan`.

Un plan vit dans l'app (« suivi dans l'app ») ou sur COROS. Un plan COROS se modifie de deux façons :
- par Claude, avec le connecteur COROS (`updateTrainingPlan`), quand l'athlète le demande dans la conversation ;
- par l'athlète dans l'écran Plan de l'app (`coach/plan_ops.py`, `coach/plan_edit.py`) : déplacer ou échanger, ajouter,
  retirer, remplacer, alléger une séance, changer ses jours de course, adapter le plan à un autre temps visé, suggestions.
  Un plan COROS met les changements en attente, affichés avant/après, puis envoyés après confirmation ; un plan suivi dans
  l'app change tout de suite et s'annule (`plan_ops.keep`, `undo`). L'historique est dans la table
  `plan_changes` (outil `modifications_plan`). Consulte-le avant de proposer un changement, pour ne pas
  défaire ce qui vient d'être réglé.
Dans les deux cas : jamais les jours passés ou réalisés, allures entre 120 et 1499 s/km.

## Règles du projet

- **Rien de personnel dans le code** : prénom, objectif, distance, seuils, ville viennent du profil (`coach/profile.py`) et des
  objectifs (`coach/goals.py`). Priorité : profil saisi > `.env` (athlète principal) > COROS > estimation > valeur neutre.
- **Plusieurs athlètes**, sans rien partager : `coach/athletes.py`. API : en-tête `X-Athlete`. CLI et MCP : `--athlete` ou `COACH_ATHLETE`.
- **Toutes les distances et tous les types d'objectif** : pas de « 10 km » en dur, pas d'objectif supposé.
- `coach/screens.py` rassemble les données d'un écran, les calculs restent dans `coach/metrics/` et `coach/service.py`.
- Interface dans `web/` : HTML, CSS et modules JavaScript sans compilation ni dépendance. Tout texte affiché passe par
  `html` (`web/js/ui.js`), qui l'échappe. Aucun script ni police d'un autre site (CSP stricte dans `coach/api.py`).
- Cinq onglets (Aujourd'hui, Plan, Objectif, Séances, Progrès) pour trois questions : que faire aujourd'hui, est-ce que je suis mon plan,
  est-ce que je me rapproche de mon objectif. Une carte = une réponse ; le reste va dans « Analyses détaillées » ou dans un panneau.
  Le temps visé (`views/aim.js`) et l'édition d'une séance (`views/editor.js`) sont écrits une fois, pour le plan en cours comme pour un brouillon.
- Un texte d'action dit ce qui vient de se passer ; une modification de plan se fait avec `kept` (`views/editor.js`), qui propose d'annuler.
- Graphiques (`web/js/charts.js`) : un seul axe vertical, un tableau des données, couleurs fixes par famille de séance.
- Vérifier un écran : chaque bouton et formulaire avec de vrais clics (pas seulement l'API), données de démo (voir README), en clair, en sombre, sur mobile et pour un athlète sans données.

Code : les réponses COROS du serveur officiel sont du texte, lu par `coach/sources/parsers.py`.
Si COROS change son format, adapte ces fonctions et `tests/test_parsers.py`. Lance `uv run pytest`
avant de committer.
