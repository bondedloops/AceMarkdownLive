#!/bin/bash
# Run install.sh against a folder of release files in a temporary HOME, and examine the result (ADR-013).
# The release workflow runs it for the built files and again for the files of the draft release.
#
# Usage: helper/scripts/verify-install.sh DIR
#   DIR  A folder with AceMarkdownLive-Preview-X.Y.Z-arm64.tar.gz, AceMarkdownLive.sublime-package, SHA256SUMS.
# Checks: install (latest and --version X.Y.Z), helper --version, codesign, no quarantine attribute,
# package bytes, --uninstall. Exit code 0 = all checks passed.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
[ $# = 1 ] && [ -d "$1" ] || { sed -n '2,8p' "$0" >&2; exit 2; }
SRC="$(cd "$1" && pwd)"
VERSION="$(tr -d ' \n' < "$ROOT/VERSION")"
(cd "$SRC" && shasum -a 256 -c SHA256SUMS)

WORK="$(mktemp -d "${TMPDIR:-/tmp}/ace-verify.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/rel/latest" "$WORK/rel/download" "$WORK/home" "$WORK/Sublime Text.app"
cp -R "$SRC" "$WORK/rel/latest/download"
cp -R "$SRC" "$WORK/rel/download/v$VERSION"
APP="$WORK/home/Library/Application Support/AceMarkdownLive/AceMarkdownLive Preview.app"
PKG="$WORK/home/Library/Application Support/Sublime Text/Installed Packages/AceMarkdownLive.sublime-package"

run() {
  env -i PATH=/usr/bin:/bin:/usr/sbin:/sbin HOME="$WORK/home" TMPDIR="$WORK" \
    ACE_RELEASE_BASE_URL="file://$WORK/rel" ACE_TEST_SUBLIME_APP="$WORK/Sublime Text.app" \
    bash -s -- "$@" < "$ROOT/install.sh"
}
check() {
  local got
  got="$("$APP/Contents/MacOS/AceMarkdownLivePreview" --version)"
  echo "verify-install.sh: helper --version: $got"
  [ "$got" = "{\"protocol\":1,\"version\":\"$VERSION\"}" ] || { echo "verify-install.sh: wrong version" >&2; exit 1; }
  codesign --verify --strict "$APP"
  if grep -q com.apple.quarantine <<< "$(xattr -r "$APP")"; then echo "verify-install.sh: quarantined" >&2; exit 1; fi
  cmp "$PKG" "$SRC/AceMarkdownLive.sublime-package"
}
run
check
run --version "$VERSION"
check
run --uninstall
[ ! -e "$APP" ] && [ ! -e "$PKG" ] || { echo "verify-install.sh: --uninstall left files" >&2; exit 1; }
echo "verify-install.sh: PASS ($VERSION: install, update with --version, uninstall)"
