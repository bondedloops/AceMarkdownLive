#!/bin/bash
# Make the release files of ADR-013 from an existing build (docs/release.md).
#
# Usage: helper/scripts/release-files.sh [--app APP] [--out DIR]
#   --app APP  The helper bundle. Default: build/AceMarkdownLive Preview.app (helper/scripts/build.sh).
#   --out DIR  Output folder. Default: build/release. The script empties it first.
#
# Output files:
#   AceMarkdownLive-Preview-X.Y.Z-arm64.tar.gz  The helper bundle. X.Y.Z comes from the root VERSION file.
#   AceMarkdownLive.sublime-package             The Sublime Text package (make package).
#   SHA256SUMS                                  The SHA-256 of the two files (shasum -a 256 format).
# The release workflow runs this script on the CI runner (D-35). The installer tests also use it.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
APP="$ROOT/build/AceMarkdownLive Preview.app"
OUT="$ROOT/build/release"
while [ $# -gt 0 ]; do
  case "$1" in
    --app) APP="$2"; shift ;;
    --out) OUT="$2"; shift ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "release-files.sh: unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done
VERSION="$(tr -d ' \n' < "$ROOT/VERSION")"
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "release-files.sh: VERSION is not valid: '$VERSION'" >&2; exit 1; }
[ -x "$APP/Contents/MacOS/AceMarkdownLivePreview" ] || { echo "release-files.sh: no helper build: $APP (run helper/scripts/build.sh)" >&2; exit 1; }
APP_VERSION="$(plutil -extract CFBundleShortVersionString raw "$APP/Contents/Info.plist")"
[ "$APP_VERSION" = "$VERSION" ] || { echo "release-files.sh: the helper has version $APP_VERSION, VERSION is $VERSION" >&2; exit 1; }
codesign --verify --strict "$APP"

rm -rf "$OUT"
mkdir -p "$OUT"
HELPER_TGZ="AceMarkdownLive-Preview-$VERSION-arm64.tar.gz"
# COPYFILE_DISABLE and --no-mac-metadata: no extended attributes and no AppleDouble files in the archive.
COPYFILE_DISABLE=1 tar --no-mac-metadata --uid 0 --gid 0 --uname root --gname wheel -czf "$OUT/$HELPER_TGZ" \
  -C "$(dirname "$APP")" "$(basename "$APP")"
make -C "$ROOT" --no-print-directory package >/dev/null
cp "$ROOT/build/AceMarkdownLive.sublime-package" "$OUT/"
(cd "$OUT" && shasum -a 256 "$HELPER_TGZ" AceMarkdownLive.sublime-package > SHA256SUMS)
echo "release-files.sh: $OUT"
cat "$OUT/SHA256SUMS"
