#!/bin/bash
# Build "AceMarkdownLive Preview.app" (ADR-005, ADR-007, ADR-011).
#
# Usage: helper/scripts/build.sh [--clt] [--debug] [--out DIR]
#   --clt      Use only the Command Line Tools (DEVELOPER_DIR=/Library/Developer/CommandLineTools).
#              This proves that Xcode is not necessary (REQ-82).
#   --debug    Debug configuration. Default: release.
#   --out DIR  Output folder. Default: <repository>/build.
#
# Output: DIR/AceMarkdownLive Preview.app, signed ad hoc. The version comes from the root VERSION file.
# The icon comes from helper/Resources/AppIcon.svg (a copy of docs/assets/icon.svg, D-34).
# The renderer bundle comes from helper/Resources/renderer/ (ADR-006). If it is missing, the script
# builds the bundle without it and shows a warning. Such a helper sends a fatal "renderer_missing" error.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
HELPER="$(dirname "$HERE")"
ROOT="$(dirname "$HELPER")"
CONFIG=release
OUT="$ROOT/build"
while [ $# -gt 0 ]; do
  case "$1" in
    --clt) export DEVELOPER_DIR=/Library/Developer/CommandLineTools ;;
    --debug) CONFIG=debug ;;
    --out) OUT="$2"; shift ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    *) echo "build.sh: unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

APP_NAME="AceMarkdownLive Preview.app"
EXE=AceMarkdownLivePreview
APP="$OUT/$APP_NAME"

echo "build.sh: configuration=$CONFIG DEVELOPER_DIR=${DEVELOPER_DIR:-(default: $(xcode-select -p 2>/dev/null || echo none))}"
echo "build.sh: swiftc=$(xcrun --find swiftc)"

# D-35: no absolute build path in the executable. The prefix map changes the source paths (#file, debug
# information) to "helper/...". "strip -S" below removes the debug map (paths of the object files).
swift build --package-path "$HELPER" -c "$CONFIG" --disable-sandbox --product "$EXE" \
  -Xswiftc -file-prefix-map -Xswiftc "$HELPER=helper"
BIN="$(swift build --package-path "$HELPER" -c "$CONFIG" --show-bin-path)/$EXE"

mkdir -p "$OUT"
[ -f "$OUT/.gitignore" ] || printf '*\n' > "$OUT/.gitignore"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$BIN" "$APP/Contents/MacOS/$EXE"
strip -S "$APP/Contents/MacOS/$EXE"
cp "$HELPER/Info.plist" "$APP/Contents/Info.plist"
# One source of truth for the version: the root VERSION file (ADR-005).
VERSION="$(tr -d ' \n' < "$ROOT/VERSION")"
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "build.sh: VERSION is not valid: '$VERSION'" >&2; exit 1; }
plutil -replace CFBundleShortVersionString -string "$VERSION" "$APP/Contents/Info.plist"
printf 'APPL????' > "$APP/Contents/PkgInfo"

# Application icon (D-34): helper/Resources/AppIcon.svg -> iconset (AceMarkdownLiveIconRender) -> .icns
# (iconutil). Both tools are in macOS and the Command Line Tools. No asset catalog (no actool).
# The output is the same for the same input (byte for byte). Info.plist names it (CFBundleIconFile).
swift build --package-path "$HELPER" -c "$CONFIG" --disable-sandbox --product AceMarkdownLiveIconRender
ICONSET="$OUT/AppIcon.iconset"
rm -rf "$ICONSET"
"$(swift build --package-path "$HELPER" -c "$CONFIG" --show-bin-path)/AceMarkdownLiveIconRender" \
  "$HELPER/Resources/AppIcon.svg" "$ICONSET"
iconutil -c icns -o "$APP/Contents/Resources/AppIcon.icns" "$ICONSET"
rm -rf "$ICONSET"
echo "build.sh: icon AppIcon.icns ($(wc -c < "$APP/Contents/Resources/AppIcon.icns" | tr -d ' ') bytes)"

RENDERER="$HELPER/Resources/renderer"
if [ -f "$RENDERER/index.html" ]; then
  mkdir -p "$APP/Contents/Resources/renderer"
  cp -R "$RENDERER/." "$APP/Contents/Resources/renderer/"
  echo "build.sh: renderer $(tr -d '\n' < "$RENDERER/VERSION" 2>/dev/null || echo '(no VERSION)') copied"
else
  echo "build.sh: WARNING: $RENDERER/index.html is missing. The bundle has no renderer." >&2
fi

plutil -lint "$APP/Contents/Info.plist" >/dev/null
codesign --force --sign - --timestamp=none "$APP"
codesign --verify --strict "$APP"
echo "build.sh: built $APP (version $VERSION)"
echo "build.sh: $(codesign -dv "$APP" 2>&1 | grep -E '^(Identifier|Signature|Format)=' | tr '\n' ' ')"
echo "build.sh: archs=$(lipo -archs "$APP/Contents/MacOS/$EXE") $(vtool -show-build "$APP/Contents/MacOS/$EXE" 2>/dev/null | awk '/minos/ {print "minos=" $2}')"
