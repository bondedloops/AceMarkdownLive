#!/bin/bash
# Copy the tap files into a checkout of the tap repository bondedloops/homebrew-tap (docs/release.md).
#
# Usage: packaging/homebrew/prepare-tap.sh TAP_CHECKOUT FORMULA
#   TAP_CHECKOUT  A git checkout of bondedloops/homebrew-tap.
#   FORMULA       The release formula: the asset ace-markdown-live.rb of the AceMarkdownLive release
#                 (made by release-formula.sh on the CI runner).
# The script copies README.md, .github/ and Formula/ace-markdown-live.rb. It does not commit or push.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
[ $# = 2 ] || { sed -n '2,9p' "$0" >&2; exit 2; }
TAP="$1"
FORMULA="$2"
[ -d "$TAP/.git" ] || { echo "prepare-tap.sh: not a git checkout: $TAP" >&2; exit 1; }
[ -f "$FORMULA" ] || { echo "prepare-tap.sh: no formula: $FORMULA" >&2; exit 1; }
if grep -q '^  sha256 "0\{64\}"' "$FORMULA"; then
  echo "prepare-tap.sh: the formula has the placeholder sha256. Use the formula of the release." >&2
  exit 1
fi
mkdir -p "$TAP/Formula" "$TAP/.github"
cp "$HERE/tap/README.md" "$TAP/README.md"
cp -R "$HERE/tap/.github/." "$TAP/.github/"
cp "$FORMULA" "$TAP/Formula/ace-markdown-live.rb"
echo "prepare-tap.sh: copied. Next: git -C <tap> status, commit on a branch, push, open a pull request."
