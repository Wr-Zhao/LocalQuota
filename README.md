<div align="center">

# LocalQuota

随时查看 **Codex、Antigravity、多个 Gemini 账号和可选的 Claude Code** 的剩余额度与重置倒计时。

Windows 和 macOS 两版均由 [@rayne-zz](https://github.com/rayne-zz) 开发与维护。<br>
基于 Kai 的 [agent-widget](https://github.com/eros69991-beep/agent-widget) 二次开发，沿用 [MIT 许可证](LICENSE)。

[![Windows x64 便携包](https://img.shields.io/badge/Windows_10_·_11-下载便携包-1263CB?style=for-the-badge)](https://github.com/rayne-zz/LocalQuota/releases/latest/download/LocalQuota-Windows-x64.zip)
[![macOS 14+ 源码安装包](https://img.shields.io/badge/macOS_14+-下载源码安装包-343942?style=for-the-badge)](https://github.com/rayne-zz/LocalQuota/releases/latest/download/LocalQuota-macOS.zip)

[Windows 使用指南](Windows/README.md) · [macOS 使用指南](macOS/README.md) · [更新记录](https://github.com/rayne-zz/LocalQuota/releases) · [反馈问题](https://github.com/rayne-zz/LocalQuota/issues)

</div>

| [Windows 10 / 11 · x64](Windows/) | [macOS 14 及以上](macOS/) |
| :--- | :--- |
| ![Windows 版桌面小组件](docs/windows-preview.png) | ![macOS 版桌面小组件](docs/preview.png) |
| 完整解压便携包，双击 **启动 LocalQuota.vbs**。已包含 Python 和界面依赖。 | 安装 Apple 命令行工具，解压源码包，双击 **安装.command**。 |

**单击小组件**，它会来到前面。点击其他窗口，其他窗口就能盖住它。想让小组件一直显示在最前面，右键选 **窗口置顶**。

拖动背景可移动小组件。点击 **↻** 后箭头转一圈，网页同步进度和结果请看各账号卡片。

## 只显示需要的额度

右键小组件 → **显示内容**，选择 **只看 Codex**、**只看 Antigravity**、某个 Gemini 账号或 **只看 Claude**，窗口会缩成一列。也可以在 **自由组合** 下逐项勾选。至少保留一列，超过四列时可横向滚动。**恢复默认（收起 Claude）** 会显示 Codex、Antigravity 和已启用的 Gemini 账号。

桌面和菜单栏或系统托盘分别记住选择。隐藏 Gemini 卡片仍会同步。要暂停该账号，在主菜单取消勾选 **同步 · 账号昵称**。

- **macOS**　右键 → **菜单栏显示**，勾选一个或多个来源，图标旁可显示短周期、每周或两者的剩余百分比。
- **Windows**　右键 → **系统托盘显示**，选择来源和周期。图标下方的短条表示剩余额度，悬停查看百分比。

## 让每张卡片显示读数

- **Codex**　用 ChatGPT 账号登录本机 Codex 并使用一次。小组件从本机会话记录读取额度。
- **Gemini · Antigravity**　登录并保持 Antigravity 运行。小组件通过本机服务读取额度。
- **Gemini 网页账号**　右键小组件添加账号，在登录该账号的浏览器中加载安装包内的 `extension` 文件夹。保留一个普通窗口，点 **↻** 刷新。网页显示已用 23% 时，圆环显示剩余 77%。
- **Claude Code（默认收起）**　右键 → **设置 Claude Code…**，确认接入后重启 Claude Code。账号有订阅额度时，回复后通过[官方状态栏](https://code.claude.com/docs/en/statusline#rate-limit-usage)更新。已有自定义状态栏会保留。接入、断开及测试范围见 [macOS 指南](macOS/README.md#可选的-claude-code-额度) 或 [Windows 指南](Windows/README.md#可选的-claude-code-额度)。

## 数据与隐私

账号配置和额度缓存保存在本机。网页同步会访问 [Google 官方用量页](https://gemini.google.com/usage)，扩展在本地计算邮箱摘要以匹配账号。截图反馈时请遮挡私人昵称。

Windows 便携包中的第三方组件适用各自许可证。
