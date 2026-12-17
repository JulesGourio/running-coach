# Running Coach

Coach de course à pied qui tourne sur ton ordinateur. Il lit les fichiers de ta montre seconde par seconde, calcule ta
charge, ta forme et ton niveau, juge chaque séance et construit tes plans : route, trail, endurance, VMA, maintien ou reprise.

![Écran d'accueil](docs/accueil.png)

*Captures faites avec les données fictives du projet.*

## Installation

Il faut [uv](https://docs.astral.sh/uv/) (il installe Python tout seul).

```bash
git clone https://github.com/JulesGourio/running-coach && cd running-coach
uv sync
uv run coach app          # ouvre http://localhost:8501
```

Puis, dans l'app :

1. **Ajoute tes séances** (Réglages) : importe des fichiers `.fit`, `.fit.gz` ou `.zip` de n'importe quelle montre (Garmin, Suunto, Polar,
   Wahoo, COROS…), y compris l'export complet de Garmin ou de Strava, ou connecte ton compte COROS.
2. **Dis ce que tu prépares** (Objectif), si tu veux : une course, un trail, un volume par semaine, de la régularité ou une VMA.
3. **Complète ton profil** si tu veux : tout ce qui manque est estimé depuis tes séances.

Pour essayer sans données, avec deux athlètes fictifs (compte environ 4 minutes de calcul) :

```bash
COACH_DATA_DIR=data-demo uv run python scripts/demo_data.py
COACH_DATA_DIR=data-demo uv run coach app
```

Sur Android, la même app tourne entière sur le téléphone : voir [android/README.md](android/README.md).

## Les écrans

| Écran | Ce qu'on y trouve |
|---|---|
| **Aujourd'hui** | la séance du jour étape par étape (ou ce que tu viens de courir), ta semaine, ton objectif, ta forme, ce qu'il faut surveiller |
| **Plan** | tout le plan semaine par semaine, ce qui est fait et ce qui reste, chaque séance modifiable ; création d'un plan, séances types |
| **Objectif** | ta course et ton temps visé, avec tes chances de le tenir ; allures kilomètre par kilomètre pour le jour J |
| **Séances** | toutes les sorties ; pour chacune : carte, analyse, allure, FC et altitude alignées, répétitions contre la cible, zones, comparaison à tes séances du même type |
| **Progrès** | niveau (temps possibles de 5 km au marathon, allures d'entraînement), volume, charge, récupération, sommeil |
| **Réglages** | profil, zones, tests de VMA, imports, COROS, athlètes, thème clair ou sombre |

![Détail d'une séance](docs/seance.png)

### Plans

![Le plan, semaine par semaine](docs/plan.png)

Six programmes : préparer une course (toute distance), préparer un trail, construire de l'endurance, développer la VMA, garder
la forme, débuter ou reprendre. Le plan part de ton volume actuel, de tes jours disponibles et du temps que tu vises ; tu peux
changer chaque séance avant de commencer. Tu peux le **suivre dans l'app**
sans aucun compte, ou le **créer dans COROS** pour l'avoir sur ta montre (COROS n'accepte un plan que s'il démarre dans les 14 jours).

**Le changer en cours de route**, dans Plan :
- glisse une séance sur un autre jour : elle se déplace, ou s'échange avec celle du jour choisi ;
- clique sur une séance pour la voir en détail, la déplacer, l'alléger, la rallonger, la remplacer ou la retirer ; **+** en ajoute une ;
- **Mes jours** répartit tout le reste du plan sur d'autres jours de la semaine, **Alléger ou charger** change plusieurs séances d'un coup ;
- dans Objectif, change ton temps visé quand tu veux : l'app propose d'adapter la course et les séances à allure course.

Un plan suivi dans l'app change tout de suite, avec un bouton Annuler. Un plan COROS attend que tu cliques sur
« Envoyer à COROS ». Les jours passés et déjà courus ne bougent jamais ; pour changer la date de la course, refais le plan.

### Plusieurs athlètes

Chaque athlète a son dossier, son profil et son compte COROS. L'app **n'a pas de mot de passe** : elle n'écoute que sur ton
ordinateur, et toute personne qui l'utilise voit tous les profils.

## Connexion à COROS (facultative)

1. **Serveur officiel** : bouton « Connecter mon compte » ou `uv run coach login`. Le mot de passe reste chez COROS ;
   l'autorisation est gardée dans le dossier de données.
2. **Repli non officiel** : `COROS_EMAIL` et `COROS_PASSWORD` dans `.env` (voir `.env.example`). Sans VFC ni sommeil, et COROS peut
   le couper. Il sert aussi au-delà de 50 fichiers FIT par jour, limite du serveur officiel.

Sans COROS, il manque seulement le sommeil, la récupération et l'envoi du plan sur la montre.

## Ce que l'app calcule

**Par séance**
- **Type d'après ce qui a été couru**, avec la structure dans le titre (« VMA courte · 12 × 400 m ») :
  récupération, footing, footing + accélérations, sortie longue, sortie longue avec allure, VMA courte,
  VMA longue, allure spécifique, seuil, tempo, fartlek, côtes, course / effort à fond (+ trail, tapis, piste).
- **Répétitions** : prises dans les tours de la montre quand ils les décrivent (séance structurée ou bouton tour,
  mêmes valeurs que l'app COROS), sinon détectées dans le flux GPS et recadrées sur le cœur de l'effort.
  Pour une séance prévue : écart à la cible en s/km, statut, régularité, baisse de régime, et une note de
  **respect du plan** sur 10. Pas de note pour une séance hors plan, ni quand tu as couru tout autre chose que prévu.
- **Discipline en endurance** : part du temps en zones faciles (objectif ≥ 90 %), allure comparée à la fourchette prévue.
- **Découplage cardiaque** (Pa:HR) : perte d'efficacité entre la 1re et la 2de moitié. Au-delà de 5 %,
  l'endurance ne suit pas sur la durée.
- **Charge et effort** :
  - charge rTSS (100 = 1 h à l'allure seuil) ;
  - TRIMP et hrTSS (charge calculée sur la FC) ;
  - allure ajustée au dénivelé et lissée (NGP) ;
  - efficacité (vitesse / FC) ;
  - temps par zone de FC et d'allure ;
  - cadence et foulée ;
  - meilleurs efforts de la séance.

**Dans le temps**
- **Forme, fatigue et fraîcheur** (CTL, ATL, TSB) calculées sur ta propre charge.
- **Ratio charge aiguë / chronique**, monotonie et contrainte (Foster).
- **Répartition facile / tempo / intense** par semaine (repère : environ 80 % facile).
- **Allure à FC fixe** sur les footings : l'indicateur le plus fiable de progrès aérobie.
- **VMA d'entraînement** (celle que tu tiens en fractionné, base de toutes les allures et des prédictions), dans cet ordre :
  1. un **test de terrain** récent (moins de 10 semaines) saisi dans Réglages : 6 minutes ou effort
     chronométré à fond (1500 m, 3000 m…). Une VMA de test progressif (VAMEVAL, navette) saisie à la main est
     affichée pour info mais pas utilisée : ces tests finissent sur un sprint et surestiment souvent ce qui se
     tient en fractionné ;
  2. sinon les **vitesses réellement tenues** ces 16 dernières semaines : chaque séance de fractionné (médiane des
     répétitions, 400 m ≈ 105 % de VMA, 1000 m ≈ 98 %) et chaque effort continu de 6 minutes ou plus donnent une VMA ;
     on garde la moyenne des deux meilleures. Au-delà de 8 semaines, une séance perd 0,5 % par semaine. La fréquence
     cardiaque n'écarte aucune séance : au poignet, elle rate souvent les efforts courts ;
  3. sinon la **relation FC-vitesse** (échauffement et répétitions alignés, prolongés jusqu'à 97 % de la FC max, lignes
     nettes seulement) ; sinon l'allure au seuil.
  Affichées en recoupement : allure seuil (≈ 87 % de VMA) et VO2max COROS (≈ 3,5 × VMA, non retenue).
- **Temps estimé sur la distance visée** (celle de l'objectif, sinon la distance de référence du profil) : médiane des
  estimations disponibles (VMA d'entraînement, allure seuil, prédiction COROS), la VMA étant convertie en temps selon
  la part tenable sur la durée. Au-delà de 45 minutes d'effort, les deux calculs de l'app sont rallongés quand le volume
  des 6 dernières semaines est court pour la distance. En trail, 100 m de montée comptent comme 1 km de plat.
- **Projection au jour de la course** et chances d'atteindre le temps visé (facultatif) : niveau actuel amélioré d'un gain
  hebdomadaire (tendance récente si elle est nette, sinon 0,4 %/semaine, au plus 0,8 %), qui s'essouffle au fil des semaines.
- **Records** : meilleur passage sur chaque distance dans les sorties lues en détail (fichier FIT) ; pour les autres, l'allure
  moyenne de la sortie donne un « au moins aussi bon » (≤).
- L'écran **D'où viennent les chiffres** (lien dans Progrès et Objectif) dit, pour chaque valeur, si elle vient de COROS, d'un
  calcul de l'app, de toi ou de Claude, et montre les séances qui prouvent la VMA.
- **Disponibilité du jour** (vert, orange, rouge) à partir de la VFC et de la FC de repos (comparées à tes
  4 dernières semaines), du sommeil et de la fraîcheur, avec un conseil sur la séance prévue.

FC max, FC au seuil et allure au seuil sont estimées depuis tes séances tant que tu ne les saisis pas dans Réglages, qui
indique d'où vient chaque valeur. Après un changement de profil, les analyses sont recalculées.

## Avec Claude Code

`.mcp.json` déclare le serveur local `running-coach`. Ouvre le dossier avec Claude Code et accepte-le : Claude peut alors lire
tes séances, ta charge, ton plan et tes alertes, et écrire le mot du coach affiché sur chaque séance. Exemples : « juge ma
séance d'hier », « fais le bilan de ma semaine ». Pour donner du contexte personnel à Claude, copie
`CLAUDE.local.example.md` en `CLAUDE.local.md` (jamais versionné).

## Commandes

| Commande | Effet |
|---|---|
| `uv run coach app [--port N] [--no-browser]` | lance l'application |
| `uv run coach athletes [--add PRÉNOM]` | liste ou ajoute un athlète |
| `uv run coach import-fit DOSSIER` | importe des fichiers FIT |
| `uv run coach login` / `sync` / `history` | connexion à COROS, synchronisation (la première charge tout), relecture de l'historique |
| `uv run coach analyze [--force]` | recalcule les analyses |
| `uv run coach status` | forme du jour dans le terminal |
| `uv run pytest` | tests |

`--athlete SLUG` (ou `COACH_ATHLETE`) choisit l'athlète. Documentation de l'API : `/api/docs`.

## Données et confidentialité

Tout reste dans `data/`, exclu de git : base SQLite, fichiers FIT, autorisation COROS. L'app ne contacte un autre serveur que dans
trois cas : COROS quand tu synchronises ; OpenStreetMap si tu demandes le fond de carte ; Open-Meteo si tu demandes la
météo d'une course (position arrondie à environ 1 km).

## Structure

```
coach/
  profile.py, goals.py, athletes.py   qui court, pour quoi
  fit.py, sources/                    fichiers FIT, COROS
  metrics/, verdict.py, service.py    calculs
  plan_builder.py, plan_edit.py, workouts.py, raceplan.py
  screens.py, plan_ops.py, api.py     ce que l'interface affiche et modifie
  mcp_server.py, cli.py
web/          interface (HTML, CSS, JavaScript, sans compilation)
dashboard/    page claude.ai pour mobile (lit COROS en direct, indépendante de l'app)
docs/         audit de la refonte
tests/
```

La police Inter (`web/fonts/`) est distribuée sous licence SIL Open Font.
