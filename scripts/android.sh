#!/usr/bin/env bash
# Builds the Android app with its Python engine and installs it on the phone plugged in by USB (USB debugging on).
#   scripts/android.sh            build and install
#   scripts/android.sh --apk      build only: android/app/build/outputs/apk/debug/app-debug.apk
#   scripts/android.sh --captures screen captures with the demo data, in android/app/build/captures
# Needs: JDK 17, the Android SDK (ANDROID_HOME, or android/local.properties), Python 3.13 (COACH_PYTHON if not on the PATH).
# Your own signing key (ANDROID_KEYSTORE_FILE and the others, see android/README.md) keeps the app's data across updates.
set -euo pipefail
cd "$(dirname "$0")/.."

case "${1:-}" in
  --captures)
    COACH_DATA_DIR=data-demo uv run python scripts/ecrans_json.py android/app/build/ecrans
    cd android
    COACH_SANS_PYTHON=1 COACH_ECRANS="$PWD/app/build/ecrans" COACH_CAPTURES="$PWD/app/build/captures" \
      ./gradlew :app:testDebugUnitTest -Proborazzi.test.record=true
    echo "Captures : android/app/build/captures"
    ;;
  *)
    (cd android && ./gradlew :app:assembleDebug)
    apk=android/app/build/outputs/apk/debug/app-debug.apk
    echo "APK : $apk"
    if [ "${1:-}" != "--apk" ]; then
      command -v adb >/dev/null || { echo "adb introuvable : installe les platform-tools d'Android, ou copie l'APK sur le téléphone."; exit 1; }
      adb install -r "$apk"
      echo "Installée. Ouvre « Carnet de course » sur le téléphone."
    fi
    ;;
esac
