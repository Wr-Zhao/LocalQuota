<div align="center">

# LocalQuota

**在桌面查看 Codex 和 Gemini 还剩多少额度、多久重置**

同时显示 Codex、Antigravity 和多个 Gemini 网页账号。圆环越短，剩余额度越少。

[![Windows x64 便携包](https://img.shields.io/badge/Windows_10_·_11-下载便携包-1263CB?style=for-the-badge)](https://github.com/rayne-zz/LocalQuota/releases/download/v1.4.4/LocalQuota-Windows-x64.zip)
[![macOS 14+ 源码安装包](https://img.shields.io/badge/macOS_14+-下载源码安装包-343942?style=for-the-badge)](https://github.com/rayne-zz/LocalQuota/releases/download/v1.4.4/LocalQuota-macOS.zip)

[Windows 使用指南](Windows/README.md) · [macOS 使用指南](MACOS.md) · [更新记录](https://github.com/rayne-zz/LocalQuota/releases) · [反馈问题](https://github.com/rayne-zz/LocalQuota/issues)

<img src="docs/windows-preview.png" width="675" alt="Windows 桌面小组件，分别显示 Codex、Antigravity 和两个 Gemini 账号的剩余额度与重置倒计时">

**Windows** · 示例中的 Codex 还剩 82% 的 5 小时额度和 61% 的周额度。剩余 20% 及以下时，圆环变红。

<img src="docs/preview.png" width="675" alt="macOS 桌面小组件，展示相同的四组示例数据">

**macOS** · “学习”和“工作”是两个独立账号的自定义昵称。每个账号都有自己的重置时间。

</div>

## 开始使用

| 系统 | 下载后怎么打开 |
| --- | --- |
| [Windows 10 / 11 x64 便携包](https://github.com/rayne-zz/LocalQuota/releases/download/v1.4.4/LocalQuota-Windows-x64.zip) | 完整解压到固定文件夹，双击 **启动 LocalQuota.vbs**。已包含 Python 和界面依赖。 |
| [macOS 14+ 源码安装包](https://github.com/rayne-zz/LocalQuota/releases/download/v1.4.4/LocalQuota-macOS.zip) | 安装 Apple 命令行工具后解压，双击 **安装.command**。[首次安装说明](MACOS.md#快速安装) |

## 让每张卡片显示读数

- **Codex**　用 ChatGPT 账号登录本机 Codex 并使用一次。小组件从本机会话记录读取额度。
- **Gemini · Antigravity**　登录并保持 Antigravity 运行。小组件通过本机服务读取额度。
- **Gemini 网页账号**　右键小组件添加账号，在登录该账号的浏览器中加载安装包内的 `extension` 文件夹。保留一个普通窗口，点 **↻** 刷新。网页显示已用 23% 时，圆环显示剩余 77%。

## 数据与隐私

账号配置和额度缓存保存在本机。网页同步会访问 [Google 官方用量页](https://gemini.google.com/usage)，扩展在本地计算邮箱摘要以匹配账号。截图反馈时请遮挡私人昵称。

基于 Kai 的 [agent-widget](https://github.com/eros69991-beep/agent-widget) 开发。项目源代码沿用 [MIT 许可证](LICENSE)，便携包中的第三方组件适用各自许可证。
