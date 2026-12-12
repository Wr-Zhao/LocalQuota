#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
out="${1:-$PWD/build}"
app="$out/LocalQuota.app/Contents"
mkdir -p "$app/MacOS" "$app/Resources/extension"
cp Info.plist "$app/"
cp login.sh usage.py claude_status.py bridge.py native-host LICENSE "$app/Resources/"
chmod 755 "$app/Resources/native-host"
cp extension/{manifest.json,worker.js,usage.js} "$app/Resources/extension/"
flags=(-O)
if [[ "${DEBUG:-0}" == 1 ]]; then flags=(-Onone -D DEBUG); fi
MACOSX_DEPLOYMENT_TARGET=14.0 xcrun swiftc "${flags[@]}" -swift-version 5 -module-cache-path "$out/cache" main.swift Models.swift WidgetView.swift AppDelegate.swift Gemini.swift -o "$app/MacOS/LocalQuota"
mkdir -p "$out/LocalQuota.iconset"
xcrun swiftc -module-cache-path "$out/cache" Icon.swift -o "$out/draw-icon"
"$out/draw-icon" "$out/LocalQuota.iconset" "$app/Resources/LocalQuota.icns"
codesign --force --sign - "$out/LocalQuota.app"
codesign --verify --strict "$out/LocalQuota.app"
