# Carnet de course sur Android

La même app que sur l'ordinateur, entière sur le téléphone : les cinq onglets (Aujourd'hui, Plan, Objectif, Séances, Progrès), les
séances types, la création et les changements de plan, la connexion à COROS. Le moteur est le paquet Python `coach` du dépôt,
embarqué avec [Chaquopy](https://chaquo.com/chaquopy/) et copié au moment de la compilation : il n'existe qu'en un exemplaire.
Les données restent sur le téléphone ; l'app ne parle qu'à COROS, quand tu l'as connecté.

## Installer

**Le plus simple** : l'onglet *Actions* du dépôt sur GitHub, workflow *Android*, dernier passage réussi, artefact
`carnet-de-course-apk`. Copie l'APK sur le téléphone et ouvre-le (Android demande d'autoriser l'installation depuis cette source).

**Depuis ton ordinateur**, avec le téléphone branché en USB et le débogage USB activé :

```bash
scripts/android.sh            # compile et installe
scripts/android.sh --apk      # compile seulement : android/app/build/outputs/apk/debug/app-debug.apk
```

Il faut le JDK 17, le SDK Android (`ANDROID_HOME`, ou `sdk.dir` dans `android/local.properties`) et Python 3.13 (variable
`COACH_PYTHON` s'il n'est pas dans le PATH). Sous Windows, dans `android` : `gradlew.bat :app:assembleDebug`, puis
`adb install -r app\build\outputs\apk\debug\app-debug.apk`.

### Ta propre clé de signature

Sans clé, chaque APK est signé avec la clé de débogage de la machine qui le compile : un APK venu d'une autre machine (la CI, un autre PC)
ne s'installe alors qu'après désinstallation, **ce qui efface les données de l'app**. Pour l'éviter, crée une clé une fois, gardée hors
du dépôt :

```bash
keytool -genkeypair -v -keystore ~/coach.keystore -alias coach -keyalg RSA -keysize 4096 -validity 10000
```

puis, avant chaque compilation : `ANDROID_KEYSTORE_FILE=~/coach.keystore`, `ANDROID_KEYSTORE_PASSWORD`, et si besoin `ANDROID_KEY_ALIAS`
et `ANDROID_KEY_PASSWORD`. Pour la CI, les mêmes en secrets du dépôt, la clé en base64 dans `ANDROID_KEYSTORE_BASE64`
(`base64 -w0 ~/coach.keystore`). Ne mets jamais la clé dans le dépôt.

## Premiers pas

1. **Réglages → COROS** : la page de connexion de COROS s'ouvre dans l'app ; le mot de passe ne passe jamais par l'app. La première
   synchronisation charge aussi les séances passées. Ensuite, elle se fait chaque matin et avec le bouton en haut des onglets.
2. Ou **Réglages → Importer des fichiers** : `.fit`, `.fit.gz`, `.zip` de n'importe quelle montre. On peut aussi *partager* un fichier
   vers l'app depuis l'app de la montre.
3. Pour reprendre tout ce qui est sur l'ordinateur : `uv run coach export` sur le PC, puis **Réglages → Importer une copie** sur le
   téléphone. Dans l'autre sens : **Enregistrer une copie**, puis `uv run coach import-archive fichier.zip`.

Un widget d'écran d'accueil montre la séance du jour et la semaine.

## Développer

- `app/src/main/java/fr/julesgourio/coach/`
  - `engine/` : le pont vers Python (`Engine.call("today")` → `coach.mobile.call`), les secrets (Keystore Android), les notifications ;
  - `ui/screens/` : un fichier par écran ; `ui/components/` : cartes, graphiques, carte, formats, et `App.kt` (page, panneaux,
    formulaires, `Actor` qui lance une opération et dit ce qui vient de se passer, avec « Annuler » pour un plan suivi dans l'app) ;
  - `work/` : synchronisation du matin (WorkManager) ; `widget/` : le widget (Glance).
- `coach/mobile.py` : toutes les opérations du téléphone, par nom, avec leurs arguments en JSON. Chaque écran appelle les mêmes fonctions
  que le web (`coach/screens.py`, `coach/actions.py`) : rien n'est calculé en Kotlin.
- Compiler sans le moteur (plus rapide, pour vérifier le Kotlin) : `COACH_SANS_PYTHON=1 ./gradlew :app:compileDebugKotlin`. Un APK
  ainsi compilé ne démarre pas : la version *release* le refuse.

### Captures d'écran

Les écrans sont rendus sans téléphone (Robolectric et Roborazzi) avec les réponses du moteur sur les données de démo :

```bash
COACH_DATA_DIR=data-demo uv run python scripts/demo_data.py   # une fois
scripts/android.sh --captures                                  # PNG dans android/app/build/captures
```

`scripts/ecrans_json.py` écrit les réponses (un fichier par athlète, dont un athlète sans données), `app/src/test/.../Ecrans.kt` ouvre
chaque écran, clique comme une personne, et capture en clair, en sombre et sans données. La CI publie l'APK et les captures à chaque
changement.
