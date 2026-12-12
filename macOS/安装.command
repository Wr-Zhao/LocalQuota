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
if [[ -L "$app" ]] || { [[ -e "$app" ]] && [[ "$(plutil -extract CFBundleIdentifier raw "$app/Contents/Info.plist")" != "local.mac.LocalQuota" ]]; }; then
    echo "目标位置已有其他应用或链接，未写入。"
    exit 1
fi
mkdir -p "$HOME/Applications"
out="$(mktemp -d "$HOME/Applications/.LocalQuotaBuild.XXXXXXXX")"
trap 'if [[ "$out" == "$HOME"/Applications/.LocalQuotaBuild.???????? ]]; then /bin/rm -rf -- "$out"; fi' EXIT
echo "正在本机编译 LocalQuota…"
DEBUG=0 bash build.sh "$out"
for pid in $(pgrep -x -u "$(id -u)" LocalQuota || true); do
    if [[ "$(ps -p "$pid" -o comm=)" != "$app/Contents/MacOS/LocalQuota" ]]; then
        echo "检测到其他位置的 LocalQuota，请自行退出后重试。"
        exit 1
    fi
    echo "新版已编译。退出正在运行的 LocalQuota 并升级？输入 y 继续，直接回车取消。"
    read -r answer
    [[ "$answer" == "y" || "$answer" == "Y" ]] || exit 0
    if [[ "$(ps -p "$pid" -o comm=)" == "$app/Contents/MacOS/LocalQuota" ]]; then
        kill -TERM "$pid"
        for i in {1..50}; do
            if ! kill -0 "$pid" 2>/dev/null; then break; fi
            sleep 0.1
        done
        if kill -0 "$pid" 2>/dev/null; then echo "旧版尚未退出，已取消升级。"; exit 1; fi
    fi
done
/usr/bin/python3 -I -B install_app.py "$out/LocalQuota.app" "$app"
shortcut="$HOME/Applications/LocalQuota - Chrome extension"
target="LocalQuota.app/Contents/Resources/extension"
if [[ ! -e "$shortcut" && ! -L "$shortcut" ]]; then
    ln -s "$target" "$shortcut" || echo "未创建扩展入口，可右键小组件在访达中显示浏览器扩展。"
elif [[ ! -L "$shortcut" || "$(readlink "$shortcut")" != "$target" ]]; then
    echo "已有同名项目，已保留。请右键小组件在访达中显示浏览器扩展。"
fi
echo "登录 Mac 后自动启动？输入 y 开启，直接回车保持原设置。"
read -r answer
if [[ "$answer" == "y" || "$answer" == "Y" ]]; then bash login.sh enable; fi
open -g "$app"
echo "安装完成。请查看桌面右上角，右键添加 Gemini 账号。"
echo "已加载网页扩展的用户请在浏览器扩展管理页重新加载 LocalQuota。"
