#!/bin/bash
# Build the helper and run all automatic helper checks (D-24). Exit code 0 = no FAIL.
#
# Usage: helper/scripts/test.sh [--clt] [--no-build] [--skip-focus-control] [--renderer-dir DIR] [--out DIR]
#   --clt                 Build with the Command Line Tools only (see build.sh).
#   --no-build            Use the existing build/AceMarkdownLive Preview.app.
#   --skip-focus-control  Do not activate the helper for the focus positive control.
#                         The focus result is then INCONCLUSIVE.
#   --renderer-dir DIR    Run the real-renderer checks with DIR, not with the bundled renderer.
#   --out DIR             Write the evidence to DIR (default: build/helper-test).
#
# Evidence: build/helper-test/ (results.json, PNG snapshots, helper logs).
# Test mode (docs/architecture.md, section 6.1, "Invisible test mode"):
#   - Local run (no CI variable): invisible. No window on a screen, no activation, no focus change.
#     The checks that need a visible window are SKIP.
#   - CI (the CI variable is set): visible. All checks. The focus check activates the helper one time
#     (not with --skip-focus-control) and then gives the focus back to the previous application.
#   - ACE_TEST_INVISIBLE=1 or 0 selects the mode. Do not use 0 on your own Mac.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
HELPER="$(dirname "$HERE")"
ROOT="$(dirname "$HELPER")"
BUILD=1
BUILD_ARGS=()
DRIVER_ARGS=()
OUT="build/helper-test"
while [ $# -gt 0 ]; do
  case "$1" in
    --clt) BUILD_ARGS+=(--clt); export DEVELOPER_DIR=/Library/Developer/CommandLineTools ;;
    --no-build) BUILD=0 ;;
    --skip-focus-control) DRIVER_ARGS+=(--skip-focus-control) ;;
    --renderer-dir) DRIVER_ARGS+=(--renderer-dir "$2"); shift ;;
    --out) OUT="$2"; shift ;;
    -h|--help) sed -n '2,20p' "$0"; exit 0 ;;
    *) echo "test.sh: unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

if [ "$BUILD" = 1 ]; then
  "$HERE/build.sh" ${BUILD_ARGS[@]+"${BUILD_ARGS[@]}"}
fi
swift build --package-path "$HELPER" -c release --disable-sandbox --product AceMarkdownLiveCoreChecks
CHECKS="$(swift build --package-path "$HELPER" -c release --show-bin-path)/AceMarkdownLiveCoreChecks"

exec python3 -I "$HERE/test_helper.py" --app "$ROOT/build/AceMarkdownLive Preview.app" \
  --checks-bin "$CHECKS" --out "$(cd "$ROOT" && mkdir -p "$OUT" && cd "$OUT" && pwd)" ${DRIVER_ARGS[@]+"${DRIVER_ARGS[@]}"}
