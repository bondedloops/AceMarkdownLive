#!/bin/bash
# Build the helper and run all automatic helper checks (D-24). Exit code 0 = no FAIL.
#
# Usage: helper/scripts/test.sh [--clt] [--no-build] [--skip-focus-control]
#   --clt                 Build with the Command Line Tools only (see build.sh).
#   --no-build            Use the existing build/AceMarkdownLive Preview.app.
#   --skip-focus-control  Do not activate the helper for the focus positive control.
#                         The focus result is then INCONCLUSIVE.
#   --renderer-dir DIR    Run the real-renderer checks with DIR, not with the bundled renderer.
#
# Evidence: build/helper-test/ (results.json, PNG snapshots, helper logs).
# The run shows a preview window for some seconds. Without --skip-focus-control, the last focus check
# activates the helper one time and then gives the focus back to the previous application.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
HELPER="$(dirname "$HERE")"
ROOT="$(dirname "$HELPER")"
BUILD=1
BUILD_ARGS=()
DRIVER_ARGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --clt) BUILD_ARGS+=(--clt); export DEVELOPER_DIR=/Library/Developer/CommandLineTools ;;
    --no-build) BUILD=0 ;;
    --skip-focus-control) DRIVER_ARGS+=(--skip-focus-control) ;;
    --renderer-dir) DRIVER_ARGS+=(--renderer-dir "$2"); shift ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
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
  --checks-bin "$CHECKS" --out "$ROOT/build/helper-test" ${DRIVER_ARGS[@]+"${DRIVER_ARGS[@]}"}
