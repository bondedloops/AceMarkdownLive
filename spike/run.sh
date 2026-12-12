#!/bin/bash
# Entry point: build with the Command Line Tools, then run all self-verifying checks.
# Exit code 0 = no FAIL. Evidence: spike/out/ (PNG snapshots, JSON).
set -euo pipefail
cd "$(dirname "$0")"
./build.sh
python3 -I driver.py
