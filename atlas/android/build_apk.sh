#!/usr/bin/env bash
# Builds the Decay Atlas Android app without Gradle, using only the Android SDK build tools.
# Usage: build_apk.sh <folder with the offline site: index.html, data/...> <output.apk> <keystore> <store password>
# Needs ANDROID_HOME (or ANDROID_SDK_ROOT) with a platform (android-24 or newer) and build-tools installed, and a JDK.
set -euo pipefail
WWW="$1"; OUT="$2"; KS="$3"; KSPASS="$4"
HERE="$(cd "$(dirname "$0")" && pwd)"; SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}"
BT="$SDK/build-tools/$(ls "$SDK/build-tools" | sort -V | tail -1)"
PLAT="$SDK/platforms/$(ls "$SDK/platforms" | sort -V | tail -1)/android.jar"
W="$(mktemp -d)"; mkdir -p "$W/flat" "$W/gen" "$W/classes" "$W/dex" "$W/assets/www"
cp -r "$WWW"/. "$W/assets/www/"
"$BT/aapt2" compile --dir "$HERE/res" -o "$W/flat/"
VER="$(date -u +%y%j%H)"   # version code grows with each build, so a newer APK installs over an older one
"$BT/aapt2" link -I "$PLAT" --manifest "$HERE/AndroidManifest.xml" --java "$W/gen" -A "$W/assets" \
  --min-sdk-version 24 --target-sdk-version 35 --version-code "$VER" --version-name "$(date -u +%Y.%m.%d)" \
  -o "$W/base.apk" "$W"/flat/*.flat
javac -source 11 -target 11 -nowarn -classpath "$PLAT" -d "$W/classes" $(find "$HERE/src" "$W/gen" -name '*.java')
"$BT/d8" --lib "$PLAT" --min-api 24 --output "$W/dex" $(find "$W/classes" -name '*.class')
cp "$W/base.apk" "$W/app.apk"; (cd "$W/dex" && zip -q -j "$W/app.apk" classes.dex)
"$BT/zipalign" -f -p 4 "$W/app.apk" "$W/aligned.apk"
"$BT/apksigner" sign --ks "$KS" --ks-pass "pass:$KSPASS" --out "$OUT" "$W/aligned.apk"
"$BT/apksigner" verify "$OUT" && echo "built $OUT ($(du -h "$OUT" | cut -f1))"
rm -rf "$W"
