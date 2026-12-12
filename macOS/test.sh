#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
for script in build.sh 安装.command login.sh native-host; do bash -n "$script"; done
/usr/bin/python3 -B -m unittest test_usage test_bridge test_claude
/usr/bin/python3 -B test_refresh.py
node test_extension.js
node test_worker.js
out="$(mktemp -d "${TMPDIR:-/tmp}/LocalQuotaTest.XXXXXXXX")"
trap 'if [[ "$out" == */LocalQuotaTest.???????? ]]; then /bin/rm -rf -- "$out"; fi' EXIT
DEBUG=0 bash build.sh "$out"
cmp claude_status.py "$out/LocalQuota.app/Contents/Resources/claude_status.py"
xcrun swiftc -module-cache-path "$out/cache" Models.swift Gemini.swift test_limits.swift -o "$out/test_limits"
"$out/test_limits"
if strings "$out/LocalQuota.app/Contents/MacOS/LocalQuota" | grep -F -- '--verify'; then exit 1; fi
# Install and upgrade only inside the temporary fixture.
ditto "$out/LocalQuota.app" "$out/upgrade.app"
/usr/bin/python3 -I -B install_app.py "$out/LocalQuota.app" "$out/installed.app"
/usr/bin/python3 -I -B install_app.py "$out/upgrade.app" "$out/installed.app"
codesign --verify --strict "$out/installed.app"
echo "Build, signature and installation passed"
