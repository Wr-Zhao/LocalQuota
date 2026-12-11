#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
trap 'echo "安装失败，请查看上方提示。按回车退出。"; read -r || true' ERR
if ! xcode-select -p >/dev/null 2>&1 || ! xcrun -find swiftc >/dev/null 2>&1; then
    echo "请安装 Apple 命令行工具，安装完成后重新打开此文件。"
    xcode-select --install
    exit 1
fi
app="$HOME/Applications/LocalQuota.app"
if pgrep -x -u "$(id -u)" LocalQuota >/dev/null; then
    echo "请先右键退出正在运行的 LocalQuota，再重新安装。"
    read -r
    exit 1
fi
if [[ -e "$app" ]] && [[ "$(plutil -extract CFBundleIdentifier raw "$app/Contents/Info.plist")" != "local.mac.LocalQuota" ]]; then
    echo "目标位置已有其他应用，未写入。"
    exit 1
fi
echo "正在本机编译 LocalQuota…"
out="$(mktemp -d "${TMPDIR:-/tmp}/LocalQuotaBuild.XXXXXXXX")"
trap 'if [[ "$out" == */LocalQuotaBuild.???????? ]]; then /bin/rm -rf -- "$out"; fi' EXIT
bash build.sh "$out"
mkdir -p "$HOME/Applications"
ditto "$out/LocalQuota.app" "$app"
codesign --verify --strict "$app"
echo "登录 Mac 后自动启动？输入 y 开启，直接回车保持原设置。"
read -r answer
if [[ "$answer" == "y" || "$answer" == "Y" ]]; then bash login.sh enable; fi
open -g "$app"
echo "安装完成。请查看桌面右上角，右键添加 Gemini 账号。"
