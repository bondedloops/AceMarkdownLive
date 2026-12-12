#!/bin/sh
# Run the committed bundle in WKWebView. Needs only the Command Line Tools.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out="$root/renderer/.build"
mkdir -p "$out"
DEVELOPER_DIR=/Library/Developer/CommandLineTools xcrun swiftc -swift-version 5 -o "$out/harness" "$here/main.swift"
"$out/harness" "$root/helper/Resources/renderer" "$root/tests/fixtures" "$here/checks.js" "$out"
echo "snapshots: $out"
