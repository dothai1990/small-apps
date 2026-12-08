#!/usr/bin/env bash
# Build APK "Theo dõi giao thông" không cần Gradle (cùng quy trình với hanzi-game/android):
#   chép web -> aapt2 -> javac -> d8 -> jar uf assets -> zipalign -> apksigner
# Cách dùng:  bash build.sh [VERSION_CODE] [VERSION_NAME]   (mặc định 1 / 0.1)
# Kết quả: ..\dist\TheoDoiGiaoThong-v<VERSION_NAME>.apk
set -euo pipefail
export PATH="/c/Program Files/Java/jdk-11/bin:$PATH"
cd "$(dirname "$0")"
SDK="${SDK:-/d/Users/thaidv/android-sdk-mini/android-13}"
KSDIR="${KSDIR:-/d/Users/thaidv/touch-game-android/keystore}"
DIST=../dist; VC="${1:-1}"; VN="${2:-0.1}"
JAR="$SDK/android.jar"; B=build
rm -rf "$B"; mkdir -p "$B/gen" "$B/obj" "$B/dex" "$B/assets/web" "$DIST"

echo "[1/6] chép index.html + vendor/leaflet vào assets"
cp ../index.html "$B/assets/web/"
cp -r ../vendor "$B/assets/web/"
if grep -q "unpkg.com" "$B/assets/web/index.html"; then echo "LỖI: index.html còn tải Leaflet từ unpkg" >&2; exit 1; fi
if find "$B/assets" -type f \( -name '*.js' -o -name '*.html' -o -name '*.css' \) -print0 | xargs -0 awk 'length($0) > 2000 { print FILENAME ":" FNR; bad=1 } END { exit bad }'; then :; else
  echo "LỖI: có dòng > 2000 ký tự trong assets" >&2; exit 1
fi

echo "[2/6] aapt2"
"$SDK/aapt2.exe" compile --dir res -o "$B/res.zip"
"$SDK/aapt2.exe" link -I "$JAR" --manifest AndroidManifest.xml --java "$B/gen" \
  --min-sdk-version 24 --target-sdk-version 33 --version-code "$VC" --version-name "$VN" --replace-version \
  -o "$B/app.unsigned.apk" "$B/res.zip"

echo "[3/6] javac"
javac -encoding UTF-8 -source 8 -target 8 -bootclasspath "$JAR" -Xlint:-options -d "$B/obj" $(find src "$B/gen" -name '*.java')

echo "[4/6] d8"
java -cp "$SDK/lib/d8.jar" com.android.tools.r8.D8 --release --min-api 24 --lib "$JAR" --output "$B/dex" $(find "$B/obj" -name '*.class')
(cd "$B/dex" && jar uf ../app.unsigned.apk classes.dex)
(cd "$B" && jar uf app.unsigned.apk assets)

echo "[5/6] zipalign"
"$SDK/zipalign.exe" -p -f 4 "$B/app.unsigned.apk" "$B/app.aligned.apk"

echo "[6/6] apksigner"
. <(tr -d '\r' < "$KSDIR/keystore.properties" | sed 's/^/KS_/')
OUT="$DIST/TheoDoiGiaoThong-v$VN.apk"
java -jar "$SDK/lib/apksigner.jar" sign --ks "$KSDIR/$KS_storeFile" --ks-key-alias "$KS_keyAlias" \
  --ks-pass "pass:$KS_storePassword" --key-pass "pass:$KS_keyPassword" --out "$OUT" "$B/app.aligned.apk"
java -jar "$SDK/lib/apksigner.jar" verify --verbose "$OUT" | head -4
rm -f "$OUT.idsig"
ls -la "$OUT"
