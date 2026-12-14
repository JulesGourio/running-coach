# Audit et refonte (décembre 2026)

## Ce que l'audit a trouvé

**Interface**
- Streamlit imposait son apparence : onglets serrés, graphiques Plotly disparates, page recalculée à chaque clic, mobile peu utilisable.
- Dix onglets au même niveau, avec des informations répétées entre Charge, Progression et Historique.
- Au moins un graphique s'affichait vide (volume du plan).
- L'installation échouait avec Python 3.15, à cause d'une dépendance de Streamlit.

**Application faite pour une seule personne**
- Objectif, date, temps visés, sexe, ville, seuils et textes (« sub-40 », « 10 km ») écrits dans le code ou le `.env`.
- Un seul athlète possible, et COROS indispensable.

**Centrée sur le 10 km**
- Prédictions, allures, générateur de plan et séances types pensés pour 10 km ; trail et objectifs sans course absents.

**Calculs**
- Les sorties sans fichier détaillé ne comptaient pas dans les semaines.
- Une répétition courue en légère descente disparaissait du total (10 × 300 m affiché « 9 × 300 m »).
- Les séances de 30/30 étaient classées « Footing + accélérations ».
- L'API arrondissait les coordonnées à environ 100 m.

## Ce qui a été fait

| Sujet | Avant | Maintenant |
|---|---|---|
| Interface | Streamlit, 10 onglets | app web locale, 5 rubriques, clair et sombre, ordinateur et mobile |
| Athlètes | un, en dur | plusieurs, données séparées |
| Réglages | fichier `.env` | écran Réglages, avec l'origine de chaque valeur estimée |
| Objectifs | un 10 km | course, trail, volume, régularité, VMA, à plusieurs |
| Plans | course de 5 km au marathon, sur COROS | 6 programmes, toute distance, dans l'app ou sur COROS |
| Séances | COROS ou dossier de `.fit` | aussi `.fit.gz` et `.zip` de toute marque, depuis l'app |
| Accès | aucune protection | pages locales seulement, écritures protégées, aucun script extérieur |

**Indicateurs ajoutés** : hausse hebdomadaire de la forme, meilleurs efforts (toujours, 90 jours, un an avant), dérive cardiaque
en endurance, cadence, écart à tes séances habituelles, calendrier annuel, semaines d'affilée, cumul par année, charge par
sport, intensité comparée à ta cible, VFC contre ta norme, résultat de course.

**Règles des graphiques** : un seul axe vertical, couleurs fixes par type de séance, repères nommés, lecture au survol ou au
clavier, tableau des données derrière les principaux graphiques.

## Ce qui reste

- **À vérifier avec un vrai compte COROS** : connexion, synchronisation, historique et envoi du plan depuis la nouvelle interface.
- **Projection du jour J** : elle prolonge la progression récente ; elle peut être optimiste sur les longues distances.
- **Côtes sans altitude fiable** : des montées courtes sans pente mesurée restent classées en footing.
- **Accès depuis le téléphone** : l'app n'a pas de mot de passe, il faudrait en ajouter un avant de l'ouvrir au réseau.
- **Langue et unités** : français et kilomètres uniquement.
- **Page claude.ai et check-in du lundi** (`dashboard/`, `.claude/skills/checkin/`) : laissés tels quels, encore propres à un athlète.
