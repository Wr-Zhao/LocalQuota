# LocalQuota for macOS

[项目首页](https://github.com/rayne-zz/LocalQuota) · [下载最新版](https://github.com/rayne-zz/LocalQuota/releases/latest) · [Windows 使用指南](https://github.com/rayne-zz/LocalQuota/blob/main/Windows/README.md)

> **原作与致谢** · LocalQuota 基于 Kai 的 [agent-widget](https://github.com/eros69991-beep/agent-widget)（[所基于版本](https://github.com/eros69991-beep/agent-widget/tree/72f134fbb6a655f0830af4b9ee2d1a15aa52fe61)）二次开发，沿用 [MIT 许可证](LICENSE)。感谢 Kai 提供桌面额度圆环和本地用量采集的基础实现。
>
> 在原作基础上，LocalQuota 增加了独立 Gemini 多账号管理、浏览器后台同步与诊断、自定义刷新频率、手动刷新按钮、可选菜单栏入口及原子升级安装器。

**把 AI 剩余额度放在 Mac 桌面上。**

A lightweight, local-first macOS desktop widget for Codex, Antigravity, multi-account Gemini, and optional Claude Code quotas.

[![macOS checks](https://github.com/rayne-zz/LocalQuota/actions/workflows/test.yml/badge.svg)](https://github.com/rayne-zz/LocalQuota/actions/workflows/test.yml)
![macOS 14+](https://img.shields.io/badge/macOS-14%2B-blue)
![License: MIT](https://img.shields.io/badge/License-MIT-green)

[下载最新版源码和安装器](https://github.com/rayne-zz/LocalQuota/archive/refs/heads/main.zip) · [快速安装](#快速安装) · [配置 Gemini 多账号](#配置-gemini-多账号) · [故障排查](#故障排查) · [隐私与权限](#隐私与权限) · [版本发布](https://github.com/rayne-zz/LocalQuota/releases) · [反馈问题](https://github.com/rayne-zz/LocalQuota/issues)

![LocalQuota 在 Mac 上并排显示 Codex、Antigravity 和两个独立 Gemini 账号](https://raw.githubusercontent.com/rayne-zz/LocalQuota/main/docs/preview.png)

*上图为示例读数。「学习」「工作」是可自定义的账号昵称。圆环显示 **剩余百分比**，剩余不超过 20% 时会变红。*

- **多源同屏**　同时查看 Codex、Antigravity 中的 Gemini，以及一个或多个独立 Gemini 网页账号的剩余额度与重置倒计时
- **轻量常驻**　贴在桌面不占程序坞，支持拖动位置、窗口置顶、右上角一键刷新（`↻`）与开机登录自启
- **可选菜单栏**　勾选任意来源和周期，每个来源用独立图标显示剩余百分比。新安装默认关闭，旧版启用过的用户继续显示 Codex 的 5 小时额度
- **本地存储**　账号绑定和额度缓存保存在这台 Mac 上。网页同步会通过浏览器访问 Google 官方用量页，扩展不申请 Cookie 权限

---

## 支持的数据源

| 显示项 | 如何开始使用 | 数据更新方式 |
| :--- | :--- | :--- |
| **Codex** | 在本机用 ChatGPT 账号登录 Codex 并使用一次 | 每分钟读取本地会话日志中的最新额度记录（支持标准 5 小时与一周窗口） |
| **Gemini · Antigravity** | 安装、登录并保持 Antigravity 运行 | 每分钟向本机回环服务查询。关闭后在小组件本次运行期间保留上次读数并标注离线 |
| **独立 Gemini 账号** | 在同一浏览器用户配置中登录 Google 账号并绑定（[见下文](#配置-gemini-多账号)） | 实验性扩展按设定频率（默认每 10 分钟）访问官方用量页。需保留至少一个普通窗口（可最小化），无需打开 Gemini App |
| **Claude Code（可选）** | [主动接入状态栏](#可选的-claude-code-额度)，需要账号提供订阅额度 | Claude Code 收到回复并提供额度后更新。仅显示可用的周期 |
| **Gemini 手动快照** | 未绑定网页账号时，通过右键菜单手动导入中文用量文字 | 手动导入只更新一次。也可选择授权辅助功能，在 Gemini App 中文「用量限额」面板刚更新时读取 |

> [!NOTE]
> 圆环显示的是**剩余量**（例如官方页面显示「已使用 23%」，这里显示 `77%`）。到达重置时间后若暂无新数据，圆环会显示「待更新」。不同账号的额度各自独立，不会合并计算。

---

## 快速安装

需要 **macOS 14 或更高版本** 和 Apple 命令行工具。正常使用无需安装第三方 Python 包。

已在 Apple Silicon 的 macOS 26 上运行。GitHub Actions 在 macOS 15 上编译并运行自动化测试，不验证桌面交互。macOS 14 和 Intel Mac 尚未实机验证。

1. **下载源码包**　下载并解压 [LocalQuota-macOS.zip](https://github.com/rayne-zz/LocalQuota/releases/latest/download/LocalQuota-macOS.zip)，或到 [Releases 页面](https://github.com/rayne-zz/LocalQuota/releases) 下载指定版本的 Source code (zip)（也可直接 `git clone https://github.com/rayne-zz/LocalQuota.git`）。
2. **准备编译工具**（已安装可跳过）　打开终端执行以下命令。
   ```sh
   xcode-select --install
   ```
3. **运行本机安装器**　打开解压目录（如果下载的是整个仓库，先进入 `macOS` 文件夹），核对并双击 **`安装.command`**。脚本会在本机编译并安装到 `~/Applications/LocalQuota.app`，安装结束时输入 `y` 可开启登录自启，直接回车保持原设置。
4. **启动使用**　在 `~/Applications` 中打开，或按 `⌘ 空格` 搜索 `LocalQuota`。单击小组件可将它移到前面，点击其他窗口即可覆盖它。拖动背景可移动位置。点击右上角 `↻` 后箭头转一圈，网页同步会在后台继续。**右键小组件**可设置持续置顶、切换菜单栏显示、设置登录自启、管理账号或退出。

<details>
<summary>展开查看 签名说明、终端安装与版本升级方法</summary>

- **本地签名说明**　本仓库为源码安装包，应用仅在本机进行临时签名（ad-hoc），未经 Apple 公证，无需关闭系统安全保护。若系统阻止直接双击 `.command`，请先核对来源与代码，再在源码目录打开终端运行以下命令。
  ```sh
  bash 安装.command
  ```
- **升级到新版**　下载新版源码并重新运行 `安装.command` 即可。脚本会先在临时目录完成编译与签名校验。若安装目录中的旧版仍在运行，会询问是否退出，再整体替换应用包。账号绑定与额度缓存保存在应用包外。
- **提醒**　如果已加载浏览器扩展，**每次升级 LocalQuota 后请在浏览器的扩展管理页点击重新加载**。

</details>

---

## 只显示需要的额度

右键小组件 → **显示内容**，选择 **只看 Codex**、**只看 Antigravity**、某个 Gemini 账号或 **只看 Claude**，窗口会缩成一列。也可以在 **自由组合** 下逐项勾选。至少保留一列，超过四列时可横向滚动。**恢复默认（收起 Claude）** 会显示 Codex、Antigravity 和已启用的 Gemini 账号。

桌面和顶部菜单栏分别记住选择。隐藏 Gemini 卡片仍会同步。要暂停该账号，在主菜单取消勾选 **同步 · 账号昵称**。

右键 → **菜单栏显示**，勾选一个或多个来源，可选择 **短周期（5 小时或当前）**、**每周** 或 **短周期 / 每周**。图标优先使用本机应用图标，未安装对应应用时使用系统符号。看到 **⚠︎** 时，读数可能来自快照、离线或未完成的同步。悬停可核对账号、两个周期和记录时间，点击可打开摘要和设置。选 **全部隐藏** 即可关闭菜单栏显示。

## 可选的 Claude Code 额度

没有 Claude 订阅可以跳过。Claude 卡片默认收起，单独勾选它只会改变显示。

1. 已使用 Claude Code 且账号提供订阅额度时，右键小组件 → **设置 Claude Code…** → **接入**。程序会在 Claude Code 用户设置 `settings.json` 中添加 `statusLine`，保留其他设置。已有自定义状态栏时会退出，不覆盖原配置。
2. 重启 Claude Code，等它回复一次。小组件从[官方状态栏的额度字段](https://code.claude.com/docs/en/statusline#rate-limit-usage)读取 5 小时与每周用量并换算为剩余百分比。没有可用字段时显示 **—**。刷新只重读本机缓存，无法主动向 Claude 查询。
3. 只想收起卡片可在 **显示内容** 中取消勾选。停止采集、移动安装目录或卸载前，选择 **设置 Claude Code… → 断开接入**，再重启 Claude Code。此操作只移除与当前安装匹配的状态栏命令并清除 Claude 额度缓存。

脚本只在本机保存额度、重置时间和记录时间，不保存会话内容、工作目录或登录令牌。此功能使用模拟额度测试，尚未用真实订阅验证。

## 配置 Gemini 多账号

独立 Gemini 账号的后台同步是实验功能。扩展读取 [Google 官方用量页](https://gemini.google.com/usage)（优先简体中文，也兼容常见英文文案），无需打开 Gemini Mac App。

> [!IMPORTANT]
> 绑定账号后还需要加载浏览器扩展。看到「快照」时，显示的是之前保存的读数。看到「网页同步」和新时间，才能确认本次已收到网页数据。真实账号的完整定时同步流程尚未验证。

> [!TIP]
> 默认支持 **Chrome**，绑定时也可选 **Edge、Brave、Arc、Chromium、Chrome Beta 或 Chrome Canary**（非 Chrome 浏览器尚未逐一实机验证）。所选浏览器对全部账号生效，请仅在**一个**浏览器用户配置中加载扩展。以下步骤以 Chrome 为例。

### 第 1 步　在桌面小组件绑定账号

1. 在浏览器打开 [Google 官方用量页](https://gemini.google.com/usage)，点击右上角头像确认完整邮箱，并观察地址栏中的账号序号。
   - 网址同时没有 `/u/` 和 `authuser` 时，默认序号通常为 **`0`**
   - 网址含 `/u/1/` 或 `authuser=1` 时序号为 **`1`**（以此类推）
2. 右键桌面小组件，选择 **添加或更新 Gemini 账号…**，依次选择浏览器、填写自定义昵称、完整邮箱和账号序号（昵称最多 16 个字符，序号为 0–99，昵称与序号均不可重复）。
3. 重复上一步可添加多个账号。右键菜单中可分别勾选或取消 **同步 · 账号昵称**。取消后会隐藏该账号并停止查询。要保留同步并收起卡片，请使用 **显示内容**。

### 第 2 步　在 Chrome 加载 `extension` 文件夹

1. 右键桌面小组件，选择 **在访达中显示浏览器扩展**。访达会选中 LocalQuota 自带的 `extension` 文件夹，先保留这个窗口。
2. 在 Chrome 右上角点击 **⋮ → 扩展程序 → 管理扩展程序**，开启 **开发者模式**，点击 **加载已解压的扩展程序**。
3. 在弹出的窗口中，**选中整个 `extension` 文件夹**，点击 **选择** 或 **打开**。可以把访达中选中的文件夹拖到这个窗口定位。若看到灰色的 `LocalQuota`，它是应用包，无法直接选择。也可以在个人主目录的「应用程序」中打开 **LocalQuota - Chrome extension** 快捷入口，确认里面有 `manifest.json` 后选择该文件夹。无需输入路径，也不用单独选择里面的 `manifest.json`。
4. 在 Chrome 的扩展程序菜单中点击 **LocalQuota · Gemini 用量**。图标显示 `✓` 后，小组件通常会在一分钟内显示「网页同步」和更新时间。

同一浏览器用户配置只需加载一次。以后点击小组件右上角的 `↻` 即可请求同步。升级 LocalQuota 后，请在扩展管理页重新加载扩展。

<details>
<summary>展开查看 同步频率、账号改名/顺序变化与后台标签行为说明</summary>

- **自定义频率**　右键小组件 → **网页同步频率**，可选每 3 / 5 / 10 / 15 / 30 分钟或「仅手动」。仅手动模式仍会同步你主动打开的 Gemini 用量页，启动和重连不会主动打开页面。
- **同步诊断**　右键小组件 → **Gemini 网页同步诊断…**，可直观查看扩展连接状态、启用中的账号序号、最近失败原因及扩展路径。
- **后台标签机制**　每轮最多同时读取两个账号。点击小组件的「↻」可同步全部账号，右键「仅刷新此账号」可补刷单个账号。浏览器已运行时，小组件可借助一个后台用量页唤醒扩展。扩展会回收自己用于同步的标签页，并保留你主动打开的页面。如遇到网页超时或未识别到用量周期，最多自动重试一次。如果你主动切换或固定了该标签，扩展会停止本次读取并保留该标签。若跳转到登录页，请在浏览器中自行登录。
- **修改昵称或序号**　用同一邮箱再次添加即可覆盖更新。扩展用页面上的邮箱摘要匹配已启用账号。落地页序号明确且不会占用其他绑定时，可自动更新序号，同一轮多个页面回退到同一邮箱时只采用与原绑定一致的读数。
- **移除与停用**　停用全部账号会断开常驻连接，仅每 10 分钟检查一次本机配置。重新启用后可点击小组件的「↻」立即同步。移除单个账号会清除该账号缓存（不会退出你的 Google 账号）。移除全部账号会同时注销本机连接器。
- **实验功能提示**　扩展的解析、断连重连与本机通信已通过自动化测试，但 Google 页面文案或登录流程可能随时变动，请以官方页面显示为准。

</details>

---

## 故障排查

| 现象 | 排查建议 |
| :--- | :--- |
| 扩展图标显示 **`!`** | 将鼠标悬停在扩展图标上查看具体原因，或右键小组件打开 **Gemini 网页同步诊断…** |
| 显示 **「扩展未连接」** | 确认扩展加载在正确的浏览器用户配置中，保持至少一个普通窗口，并点击一次扩展图标 |
| 显示 **「请打开普通窗口」** | 打开一个非隐身（普通）浏览器窗口（可最小化），隐身窗口不参与同步 |
| 显示 **「请检查登录或网络」** | 浏览器没有提供跳转目标。请手动打开官方用量页，分别检查网络和 Google 登录状态 |
| 显示 **「请重新登录」** | 浏览器中的 Google 登录态已失效或跳转到登录页，打开官方用量页重新登录后再试 |
| 显示 **「请核对账号」** 或 **「未识别账号」** | 检查用量页右上角头像邮箱与绑定序号是否一致。无法确认身份时不会覆盖旧数据 |
| 显示 **「网页超时」**、**「未识别用量」** 或 **「同步延迟」** | 手动打开官方用量页确认「当前用量」和「每周限额」均正常加载。网络代理波动或页面改版可能影响读取 |
| **Codex** 数值未变化 | 确认本机 Codex 最近有新的会话用量记录（其他设备产生的消耗可能要等本机产生新记录后才反映出来） |
| **Antigravity** 显示离线 | 启动并登录 Antigravity 桌面端（仅支持提供本机配额服务的版本） |
| 桌面找不到小组件 | 按 `⌘ 空格` 重新打开 LocalQuota，找到后右键打开 **菜单栏显示** 并勾选任一来源，下次可直接从菜单栏置顶或移到右上角 |

---

## 隐私与权限

- **本地存储**　账号绑定、额度缓存和同步频率保存在 `~/Library/Application Support/LocalQuota/`。窗口位置和菜单栏偏好由 macOS 管理。启用登录启动后，脚本会在 `~/Library/LaunchAgents/` 写入启动项。LocalQuota 没有云端收集服务，不主动写入 iCloud。
- **各数据源的读取范围**
  - **Codex**　仅从本机会话日志末尾筛选 `token_count` 额度事件，不读取登录令牌。
  - **Antigravity**　仅向经过进程路径与 `127.0.0.1` 监听端口双重核对的本机回环地址请求配额，禁用代理（`--noproxy '*'`）。
  - **独立 Gemini**　扩展仅申请 `https://gemini.google.com/*`、定时器、会话存储与本机消息权限，**不申请 Cookie 或浏览历史权限**。邮箱在网页内转换为 SHA-256 摘要，用于和本机绑定比对。摘要不等于匿名化。昵称会显示在桌面和菜单栏，请避免填写真实邮箱。绑定时，程序也会在选定浏览器的 NativeMessagingHosts 目录注册本机连接器。
- **连接器隔离**　Native Messaging 连接器仅放行本扩展的固定 ID，且不会在未启用网页同步时保持后台常驻。网页同步不需要 macOS 辅助功能权限。
- **免责声明**　本项目不隶属于 OpenAI、Google 或 Anthropic。请勿在公开 Issue 中附带账号配置文件、登录文件、完整日志或未打码的个人截图。

---

## 登录启动、卸载与开发测试

<details>
<summary>展开查看 卸载步骤与本地开发测试命令</summary>

### 登录启动与完整卸载
- **登录启动**　直接在右键菜单勾选/取消 **登录时启动**，或在源码目录运行 `bash login.sh enable` / `bash login.sh disable`。
- **完整卸载**　接入过 Claude Code 的用户，请先选择 **设置 Claude Code… → 断开接入** 并重启 Claude Code。
  1. 右键小组件 → **停用同步并移除所有账号…**（会自动注销本机连接器）
  2. 在浏览器扩展管理页移除 LocalQuota 扩展
  3. 取消 **登录时启动**，退出小组件并删除 `~/Applications/LocalQuota.app` 和安装器创建的 `LocalQuota - Chrome extension` 快捷入口
  4. 如需彻底清空残余快照，删除 `~/Library/Application Support/LocalQuota/`

### 开发与回归测试

运行测试还需要 Node.js。在 macOS 安装包根目录或仓库的 `macOS/` 目录执行以下命令。

```sh
bash build.sh    # 编译并签名生成 build/LocalQuota.app
bash test.sh     # 运行 Python、Node.js、Swift 全部单测，并在临时目录验证安装与原子升级
```

反馈问题时请附上 macOS 版本、LocalQuota 版本、出错的数据源以及诊断弹窗中的错误提示（请勿包含个人隐私信息）。

</details>
