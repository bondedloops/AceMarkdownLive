#!/bin/bash
# Write the formula for a release: packaging/homebrew/ace-markdown-live.rb with the release url and the
# sha256 of the source archive (docs/release.md, ADR-005). The release workflow runs it on the CI runner.
#
# Usage: packaging/homebrew/release-formula.sh VERSION ARCHIVE [URL] > ace-markdown-live.rb
#   VERSION  MAJOR.MINOR.PATCH. Must be the content of the root VERSION file.
#   ARCHIVE  The source archive (make dist): ace-markdown-live-VERSION.tar.gz.
#   URL      Default: the release asset https://github.com/bondedloops/AceMarkdownLive/releases/download/
#            vVERSION/ace-markdown-live-VERSION.tar.gz. A file:// URL is for a local tap test.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
[ $# -ge 2 ] && [ $# -le 3 ] || { sed -n '2,10p' "$0" >&2; exit 2; }
VERSION="$1"
ARCHIVE="$2"
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "release-formula.sh: VERSION is not valid: '$VERSION'" >&2; exit 1; }
FILE_VERSION="$(tr -d ' \n' < "$ROOT/VERSION")"
[ "$VERSION" = "$FILE_VERSION" ] || { echo "release-formula.sh: $VERSION is not the VERSION file ($FILE_VERSION)" >&2; exit 1; }
[ -f "$ARCHIVE" ] || { echo "release-formula.sh: no archive: $ARCHIVE" >&2; exit 1; }
URL="${3:-https://github.com/bondedloops/AceMarkdownLive/releases/download/v$VERSION/ace-markdown-live-$VERSION.tar.gz}"
SHA="$(shasum -a 256 "$ARCHIVE" | cut -d' ' -f1)"
FORMULA="$HERE/ace-markdown-live.rb"
[ "$(grep -c '^  url ' "$FORMULA")" = 1 ] && [ "$(grep -c '^  sha256 ' "$FORMULA")" = 1 ] ||
  { echo "release-formula.sh: the formula must have one '  url' line and one '  sha256' line" >&2; exit 1; }
sed -e "s|^  url .*|  url \"$URL\"|" -e "s|^  sha256 .*|  sha256 \"$SHA\"|" "$FORMULA"
