# LocalQuota for Windows

[项目首页](https://github.com/rayne-zz/LocalQuota) · [下载最新版](https://github.com/rayne-zz/LocalQuota/releases/latest) · [macOS 使用指南](https://github.com/rayne-zz/LocalQuota/blob/main/macOS/README.md)

> Windows 和 macOS 两版均由 [@rayne-zz](https://github.com/rayne-zz) 开发与维护，基于 Kai 的 [agent-widget](https://github.com/eros69991-beep/agent-widget) 二次开发，沿用 MIT 许可证。

把 **Codex**、**Antigravity（Gemini）**、**独立 Gemini 网页多账号** 与可选的 **Claude Code** 的剩余额度与重置倒计时放在 Windows 桌面上。

## 主要特性

- **多源同屏**：同时展示 Codex、Antigravity 中的 Gemini，以及一个或多个独立 Gemini 网页账号的剩余百分比与重置倒计时（剩余 ≤ 20% 时圆环变红）。
- **轻量桌面小组件**：无边框圆角深色卡片，不占任务栏，支持鼠标左键拖动、单击前移（点击其他窗口即可覆盖）、右键选择持续置顶、右上角一键刷新（`↻`）、超过四列时用鼠标滚轮横向滚动。
- **系统托盘摘要**　默认显示 Codex。每个选中的来源都有独立图标，悬停查看百分比，右键打开摘要和完整菜单，左键唤起小组件。
- **独立 Gemini 多账号浏览器同步**：自带 Chromium MV3 扩展（`extension/`），支持 Chrome / Edge / Brave / Chromium 等浏览器，通过 Windows 注册表（`HKCU\...\NativeMessagingHosts`）自动注册本机连接器。
- **纯本地存储**：所有账号绑定、额度缓存与设置均保存在 `%LOCALAPPDATA%\LocalQuota`，无云端收集，扩展不申请 Cookie 或历史记录权限。

## 快速开始

[下载 Windows x64 便携包](https://github.com/rayne-zz/LocalQuota/releases/latest/download/LocalQuota-Windows-x64.zip)，完整解压到当前用户可写的固定目录。包内含 Python、PyQt5 和 psutil。升级前先从托盘退出旧版，再解压新版。移动文件夹后请重新注册浏览器绑定和快捷方式。

1. **直接运行**：双击目录中的 `启动 LocalQuota.vbs`（无黑框启动）。
2. **安装快捷方式与开机自启**：双击 `安装.bat`，自动检测 Python / PyQt5 环境、创建桌面和开始菜单快捷方式、可选开启开机登录自启并启动小组件。
3. **右键小组件**：可进行立即刷新、窗口置顶、移到右上角、开关托盘图标、开关开机自启、调整同步频率、添加/管理 Gemini 账号、查看同步诊断或导入手动快照。

## 只显示需要的额度

右键小组件 → **显示内容**，选择 **只看 Codex**、**只看 Antigravity**、某个 Gemini 账号或 **只看 Claude**，窗口会缩成一列。也可以在 **自由组合** 下逐项勾选。至少保留一列，超过四列时可横向滚动。**恢复默认（收起 Claude）** 会显示 Codex、Antigravity 和已启用的 Gemini 账号。

桌面和系统托盘分别记住选择。隐藏 Gemini 卡片仍会同步。要暂停该账号，在主菜单取消勾选 **同步 · 账号昵称**。

右键 → **系统托盘显示**，勾选一个或多个来源。选择 **短周期（5 小时或当前）**、**每周** 或 **短周期 / 每周**。图标下方有两条时，左侧是短周期，右侧是每周。悬停查看具体百分比。选 **全部隐藏** 可关闭托盘显示。

## 可选的 Claude Code 额度

没有 Claude 订阅可以跳过。Claude 卡片默认收起，单独勾选它只会改变显示。

1. 已使用 Claude Code 且账号提供订阅额度时，右键小组件 → **设置 Claude Code…** → **接入**。程序会在 Claude Code 用户设置 `settings.json` 中添加 `statusLine`，保留其他设置。已有自定义状态栏时会退出，不覆盖原配置。
2. 重启 Claude Code，等它回复一次。小组件从[官方状态栏的额度字段](https://code.claude.com/docs/en/statusline#rate-limit-usage)读取 5 小时与每周用量并换算为剩余百分比。没有可用字段时显示 **—**。刷新只重读本机缓存，无法主动向 Claude 查询。
3. 只想收起卡片可在 **显示内容** 中取消勾选。停止采集、移动安装目录或卸载前，选择 **设置 Claude Code… → 断开接入**，再重启 Claude Code。此操作只移除与当前安装匹配的状态栏命令并清除 Claude 额度缓存。

脚本只在本机保存额度、重置时间和记录时间，不保存会话内容、工作目录或登录令牌。此功能使用模拟额度测试，尚未用真实订阅验证。

## 配置独立 Gemini 网页多账号

1. 在 Chrome / Edge 打开 [Google Gemini 用量页](https://gemini.google.com/usage)，确认右上角头像邮箱与网址中的账号序号（无 `/u/N/` 且无 `authuser` 时为 `0`，`/u/1/` 或 `authuser=1` 为 `1`）。
2. 右键小组件 → **添加或更新 Gemini 账号…**，选择浏览器、填写昵称、完整邮箱和账号序号，点击 **绑定并显示扩展**。
3. 在浏览器打开扩展管理页（`chrome://extensions` 或 `edge://extensions`），开启 **开发者模式**，点击 **加载已解压的扩展程序**，选择本目录下的 `extension` 文件夹。
4. 点桌面小组件右上角 **↻**。卡片显示「网页同步」及时间后，可与官网的已使用百分比核对。

## 隐私与升级

Windows 在 `%LOCALAPPDATA%\LocalQuota` 保存账号昵称、邮箱的 SHA-256 摘要、浏览器序号和近期额度。请选择适合在桌面展示的昵称。同步诊断用序号代替昵称。截图求助前请遮挡桌面上的个人信息。

升级前从系统托盘退出旧版。将安装包解压到固定目录，使用原有账号时可直接启动。若安装路径改变，请在新的目录重新绑定，并在浏览器里加载新版扩展。移除账号会清理对应的额度和异常记录。

## 本地开发与测试

```powershell
python -m pip install PyQt5 psutil
python -m unittest discover -s tests -v
```

## 目录结构

- `localquota/claude_status.py` 处理可选的 Claude Code 状态栏接入与额度缓存
- `localquota/usage_win.py`：Windows 下的 Codex 本地日志解析与 Antigravity 回环接口采集（支持 `h2c` HTTP/2 与 HTTP/1.1）
- `localquota/bridge_win.py`：Windows Native Messaging Host、注册表管理、文件锁与实时事件推送
- `localquota/widget_view.py`：PyQt5 桌面圆环小组件 UI
- `localquota/dialogs.py`：账号绑定、同步诊断与手动快照导入弹窗
- `localquota/app.py`：主程序、系统托盘、右键菜单与单实例控制
- `extension/`：Chromium MV3 浏览器扩展
- `tests/`：单元测试与 UI 离屏渲染验证
