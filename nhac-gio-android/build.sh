#!/usr/bin/env bash
# Build APK "Nhắc giờ" không cần Gradle (cùng quy trình với hanzi-game/android):
#   aapt2 (tài nguyên + manifest) -> javac -> d8 -> zipalign -> apksigner
# Cách dùng:  bash build.sh [VERSION_CODE] [VERSION_NAME]      (mặc định 1 / 1.0)
# Kết quả: build/nhac-gio.apk
# Cần: JDK 11, SDK tối thiểu ở D:\Users\thaidv\android-sdk-mini\android-13,
#      keystore ở D:\Users\thaidv\touch-game-android\keystore (dùng chung, không chép vào dự án).
set -euo pipefail
export PATH="/c/Program Files/Java/jdk-11/bin:$PATH"
cd "$(dirname "$0")"
SDK="${SDK:-/d/Users/thaidv/android-sdk-mini/android-13}"
KSDIR="${KSDIR:-/d/Users/thaidv/touch-game-android/keystore}"
VC="${1:-1}"; VN="${2:-1.0}"
JAR="$SDK/android.jar"; B=build
rm -rf "$B"; mkdir -p "$B/gen" "$B/obj" "$B/dex"

echo "[1/6] aapt2 compile + link"
"$SDK/aapt2.exe" compile --dir res -o "$B/res.zip"
"$SDK/aapt2.exe" link -I "$JAR" --manifest AndroidManifest.xml --java "$B/gen" \
  --min-sdk-version 26 --target-sdk-version 33 \
  --version-code "$VC" --version-name "$VN" --replace-version \
  -o "$B/app.unsigned.apk" "$B/res.zip"

echo "[2/6] javac"
javac -encoding UTF-8 -source 8 -target 8 -bootclasspath "$JAR" -Xlint:-options \
  -d "$B/obj" $(find src "$B/gen" -name '*.java')

echo "[3/6] d8"
java -cp "$SDK/lib/d8.jar" com.android.tools.r8.D8 --release --min-api 26 \
  --lib "$JAR" --output "$B/dex" $(find "$B/obj" -name '*.class')
(cd "$B/dex" && jar uf ../app.unsigned.apk classes.dex)

echo "[4/6] zipalign"
"$SDK/zipalign.exe" -p -f 4 "$B/app.unsigned.apk" "$B/app.aligned.apk"

echo "[5/6] apksigner"
. <(tr -d '\r' < "$KSDIR/keystore.properties" | sed 's/^/KS_/')
OUT="$B/nhac-gio.apk"
java -jar "$SDK/lib/apksigner.jar" sign --ks "$KSDIR/$KS_storeFile" \
  --ks-key-alias "$KS_keyAlias" \
  --ks-pass "pass:$KS_storePassword" --key-pass "pass:$KS_keyPassword" \
  --out "$OUT" "$B/app.aligned.apk"
rm -f "$OUT.idsig"

echo "[6/6] kiểm tra"
java -jar "$SDK/lib/apksigner.jar" verify --verbose "$OUT" | head -6
ls -la "$OUT"
