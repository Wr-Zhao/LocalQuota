<div align="center">

# LocalQuota

在桌面查看 **Codex、Antigravity 和多个 Gemini 账号** 的剩余额度与重置倒计时。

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

## 让每张卡片显示读数

- **Codex**　用 ChatGPT 账号登录本机 Codex 并使用一次。小组件从本机会话记录读取额度。
- **Gemini · Antigravity**　登录并保持 Antigravity 运行。小组件通过本机服务读取额度。
- **Gemini 网页账号**　右键小组件添加账号，在登录该账号的浏览器中加载安装包内的 `extension` 文件夹。保留一个普通窗口，点 **↻** 刷新。网页显示已用 23% 时，圆环显示剩余 77%。

## 数据与隐私

账号配置和额度缓存保存在本机。网页同步会访问 [Google 官方用量页](https://gemini.google.com/usage)，扩展在本地计算邮箱摘要以匹配账号。截图反馈时请遮挡私人昵称。

Windows 便携包中的第三方组件适用各自许可证。
