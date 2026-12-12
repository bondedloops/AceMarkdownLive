#!/bin/bash
# Build the spike helper with the Command Line Tools only (no Xcode), then make two bundles:
#   build/AceSpike.app       Info.plist has NSAllowsArbitraryLoadsInWebContent = true (ADR-010)
#   build/AceSpikeNoATS.app  Info.plist has no ATS key (control case for R-01)
set -euo pipefail
cd "$(dirname "$0")"
export DEVELOPER_DIR=/Library/Developer/CommandLineTools
echo "DEVELOPER_DIR=$DEVELOPER_DIR"
xcrun --find swiftc
swift build -c release --disable-sandbox 2>&1 | tail -n 5
BIN="$(swift build -c release --show-bin-path)/AceSpike"
./fetch-mermaid.sh

make_bundle() {  # name bundle_id ats(0|1)
  local name="$1" bid="$2" ats="$3" app="build/$1.app"
  rm -rf "$app"
  mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources/web"
  cp "$BIN" "$app/Contents/MacOS/AceSpike"
  cp web/* "$app/Contents/Resources/web/"
  cp build/vendor/mermaid.min.js "$app/Contents/Resources/web/"
  local atsxml=""
  if [ "$ats" = 1 ]; then
    atsxml=$'\t<key>NSAppTransportSecurity</key>\n\t<dict><key>NSAllowsArbitraryLoadsInWebContent</key><true/></dict>\n'
  fi
  python3 - "$app/Contents/Info.plist" "$name" "$bid" "$atsxml" <<'PY'
import sys
out, name, bid, ats = sys.argv[1:5]
s = open("Info.plist.in").read().replace("@NAME@", name).replace("@BUNDLE_ID@", bid).replace("@ATS@", ats)
open(out, "w").write(s)
PY
  plutil -lint "$app/Contents/Info.plist" >/dev/null
  codesign --force --sign - "$app" 2>/dev/null
  codesign --verify "$app"
  echo "built $app ($(codesign -dv "$app" 2>&1 | rg -o 'Signature=\S+'))"
}
make_bundle AceSpike dev.bondedloops.acespike 1
make_bundle AceSpikeNoATS dev.bondedloops.acespike.noats 0
vtool -show-build "build/AceSpike.app/Contents/MacOS/AceSpike" 2>/dev/null | rg -i 'minos|platform' || true
