#!/bin/bash
# Download the pinned mermaid npm tarball and verify its npm integrity hash.
# No Node.js is needed: the tarball has a prebuilt IIFE bundle (dist/mermaid.min.js).
set -euo pipefail
cd "$(dirname "$0")"
VER=12.4.1
SHA512=8uCLCSeow+N6CrNzAB54lbNFipC1DOPXZeOTeSlfvJaNUohg0A9eebmJNxs4Ik/OyEDqmF2thvyCzkwkmNnTtg==
OUT=build/vendor/mermaid.min.js
if [ -f "$OUT" ] && [ -f build/vendor/VERSION ] && [ "$(cat build/vendor/VERSION)" = "$VER" ]; then
  exit 0
fi
mkdir -p build/vendor/tmp
curl -fsSL -o build/vendor/tmp/mermaid.tgz "https://registry.npmjs.org/mermaid/-/mermaid-$VER.tgz"
GOT=$(openssl dgst -sha512 -binary build/vendor/tmp/mermaid.tgz | base64 | tr -d '\n')
if [ "$GOT" != "$SHA512" ]; then echo "mermaid integrity mismatch: $GOT" >&2; exit 1; fi
tar xzf build/vendor/tmp/mermaid.tgz -C build/vendor/tmp package/dist/mermaid.min.js
mv build/vendor/tmp/package/dist/mermaid.min.js "$OUT"
rm -rf build/vendor/tmp
echo "$VER" > build/vendor/VERSION
echo "mermaid $VER fetched, integrity OK"
