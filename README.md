# LocalQuota · Windows 和 macOS 桌面额度小组件

在桌面查看 Codex、Antigravity 和独立 Gemini 账号的剩余额度与重置时间。每个账号单独显示，右上角 ↻ 可以立即刷新。

| 系统 | 下载 | 启动 |
| --- | --- | --- |
| **Windows 10 / 11 x64** | [Windows 便携包](https://github.com/rayne-zz/LocalQuota/releases/download/v1.4.2/LocalQuota-Windows-x64.zip) | 完整解压到固定文件夹，双击 **启动 LocalQuota.vbs**。已包含 Python 和界面依赖。 |
| **macOS 14+** | [macOS 安装包（源码及安装脚本）](https://github.com/rayne-zz/LocalQuota/releases/download/v1.4.2/LocalQuota-macOS.zip) | 解压后双击 **安装.command**，首次使用需安装 Apple 命令行工具。 |

[Windows 安装与账号绑定](Windows/README.md) · [macOS 安装与账号绑定](MACOS.md) · [版本发布](https://github.com/rayne-zz/LocalQuota/releases)

## Windows

<img src="docs/windows-preview.png" width="675" alt="Windows 小组件预览，使用示例额度">

可拖动窗口、设置置顶或通过系统托盘查看摘要。使用 Chrome 或 Edge 的独立 Gemini 账号时，在小组件右键菜单绑定账号，再加载便携包中的 `extension` 文件夹。

## macOS

<img src="docs/preview.png" width="675" alt="macOS 小组件预览，使用示例额度">

可将小组件放在桌面或在菜单栏查看额度。安装脚本支持升级已有版本。[查看安装、升级与卸载说明](MACOS.md)

## 额度从哪里来

- **Codex** 读取本机使用记录。**Antigravity** 读取正在运行的本机服务。
- **独立 Gemini 账号** 通过浏览器扩展读取 Google 官方用量页。网页显示「已使用 23%」时，桌面显示「剩余 77%」。
- 账号绑定与额度缓存保存在当前电脑。独立账号的用量彼此分开，可单独刷新。

LocalQuota 基于 Kai 的 [agent-widget](https://github.com/eros69991-beep/agent-widget) 开发。项目源代码沿用 [MIT 许可证](LICENSE)，Windows 包中的第三方组件适用各自许可证。
