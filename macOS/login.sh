#!/bin/bash
set -eu
label=local.mac.LocalQuota
domain="gui/$(id -u)"
file="$HOME/Library/LaunchAgents/$label.plist"
app="$HOME/Applications/LocalQuota.app"
case "${1:-enable}" in
  enable)
    test -x "$app/Contents/MacOS/LocalQuota"
    mkdir -p "$HOME/Library/LaunchAgents"
    if [[ ! -e "$file" ]]; then
      /usr/bin/python3 -I - "$file" "$app" "$label" <<'PY'
import plistlib,sys
with open(sys.argv[1],"xb") as f:
    plistlib.dump(dict(Label=sys.argv[3],ProgramArguments=["/usr/bin/open","-g",sys.argv[2]],RunAtLoad=True),f)
PY
    fi
    plutil -lint "$file"
    launchctl enable "$domain/$label"
    launchctl print "$domain/$label" >/dev/null 2>&1 || launchctl bootstrap "$domain" "$file"
    ;;
  disable)
    launchctl bootout "$domain/$label" 2>/dev/null || true
    if [[ -f "$file" ]] && [[ "$(plutil -extract Label raw "$file")" == "$label" ]]; then
      unlink "$file"
    fi
    ;;
  *) exit 2 ;;
esac
