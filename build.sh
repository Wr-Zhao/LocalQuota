#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
out="${1:-$PWD/build}"
app="$out/LocalQuota.app/Contents"
mkdir -p "$app/MacOS" "$app/Resources/extension"
cp Info.plist "$app/"
cp usage.py bridge.py native-host LICENSE "$app/Resources/"
chmod 755 "$app/Resources/native-host"
cp extension/{manifest.json,worker.js,usage.js} "$app/Resources/extension/"
MACOSX_DEPLOYMENT_TARGET=14.0 xcrun swiftc -O -swift-version 5 -module-cache-path "$out/cache" main.swift Gemini.swift -o "$app/MacOS/LocalQuota"
codesign --force --sign - "$out/LocalQuota.app"
codesign --verify --strict "$out/LocalQuota.app"
