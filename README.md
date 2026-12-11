# LocalQuota

在 Mac 桌面分别显示 Codex、Antigravity 中的 Gemini 和独立 Gemini App 的剩余额度。各组保留自己的记录时间，读数过期后显示「待更新」。右键可刷新、置顶、导入快照或退出，按住拖动可调整位置。

## 数据来源

| 来源 | 读取方式 | 更新条件 |
| --- | --- | --- |
| Codex | 在本机最近的会话日志中筛选用量事件 | 每分钟检查一次，需有新的本机用量记录 |
| Gemini · Antigravity | 核对本机进程和监听端口，通过回环地址读取 Gemini 配额 | Antigravity 正在运行并已登录，离线时仅显示本次运行的上次读数 |
| Gemini App | 独立应用的中文「用量限额」面板 | 手动导入，或授权后在面板刚更新时读取 |

显示的是剩余百分比。重置时间取自各自的数据源。不同服务以及浏览器与桌面 App 可能使用不同账号。切换账号后应清除旧快照，并等待新记录。

## 构建与安装

在 macOS 26 的 Apple Silicon Mac 上测试，需要 Apple 命令行开发工具、Swift 和系统 Python 3。以下命令从仓库根目录执行。更新前请退出旧版。

```sh
bash build.sh
mkdir -p "$HOME/Applications"
ditto ../LocalQuota.app "$HOME/Applications/LocalQuota.app"
open "$HOME/Applications/LocalQuota.app"
```

应用使用本机临时签名。可选运行 `bash login.sh enable`，让当前用户登录后自动打开应用。运行 `bash login.sh disable` 可取消登录启动。卸载时先取消启动，退出应用，再移除个人应用程序目录下的 LocalQuota.app。

## 独立 Gemini App

在 Gemini 的「账号和设置 → 设置 → 用量限额」查看当前和每周的已用百分比及重置时间。右键小组件，选择「导入 Gemini App 用量」，按格式填写或粘贴中文用量文字，时间采用本机时区和 24 小时制。也可以查看 [Gemini 网页用量](https://gemini.google.com/usage)，请先核对账号。

可选的辅助功能权限范围较广，默认不要求授权。允许后，小组件会尝试读取 Gemini 已打开且标有「刚刚」的中文用量窗口。打开该面板后右键立即刷新最可靠。面板关闭或内容已过时时保留快照。界面语言、布局变化可能影响读取。该功能不能在后台独立查询 Google 账号。

## 隐私

不读取 Codex 登录令牌，不导出浏览器 Cookie，不接入 Claude，不同步 iCloud。Antigravity 的本地验证值仅在内存中使用。独立 Gemini 快照只包含百分比和时间，保存在 `~/Library/Application Support/LocalQuota/Gemini.json`，可通过右键菜单清除。手动打开网页会使用默认浏览器。登录启动项为 `~/Library/LaunchAgents/local.mac.LocalQuota.plist`。

## 来源与许可

基于 [Kai 的 agent-widget](https://github.com/eros69991-beep/agent-widget/tree/72f134fbb6a655f0830af4b9ee2d1a15aa52fe61) 改编。保留原项目的 [MIT 许可](LICENSE)。
