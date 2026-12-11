#!/bin/bash
set -eu
cd "$(dirname "$0")"
app=../LocalQuota.app/Contents
mkdir -p "$app/MacOS" "$app/Resources"
cp Info.plist "$app/"
cp usage.py LICENSE "$app/Resources/"
swiftc -O -swift-version 5 -module-cache-path "$PWD/../local-cache" main.swift Gemini.swift -o "$app/MacOS/LocalQuota"
codesign --force --sign - ../LocalQuota.app
codesign --verify --strict ../LocalQuota.app
