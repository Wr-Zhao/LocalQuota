"""Dark-styled PyQt5 dialogs for binding accounts, diagnostics, and manual snapshot import."""

from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from localquota import bridge_win, gemini_store
from localquota.models import Pair
from localquota.paths import extension_dir

DARK_DIALOG_STYLE = """
QDialog {
    background-color: #161B22;
    color: #F0F6FC;
    font-family: "Microsoft YaHei UI";
    font-size: 13px;
}
QLabel {
    color: #E6EDF3;
}
QLabel#hint {
    color: #9BA7B4;
    font-size: 12px;
}
QLabel#error {
    color: #FF7B72;
    font-size: 12px;
    font-weight: 600;
}
QLineEdit, QComboBox, QPlainTextEdit {
    background-color: #0D1117;
    color: #F0F6FC;
    border: 1px solid #30363D;
    border-radius: 6px;
    padding: 6px 8px;
    selection-background-color: #1F6FEB;
}
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {
    border-color: #58A6FF;
}
QComboBox QAbstractItemView {
    background-color: #161B22;
    color: #F0F6FC;
    selection-background-color: #1F6FEB;
}
QPushButton {
    background-color: #21262D;
    color: #F0F6FC;
    border: 1px solid #30363D;
    border-radius: 6px;
    padding: 6px 14px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #30363D;
}
QPushButton#primary {
    background-color: #1F6FEB;
    border-color: #388BFD;
    color: #FFFFFF;
}
QPushButton#primary:hover {
    background-color: #388BFD;
}
"""


class BindAccountDialog(QDialog):
    """Dialog for adding or updating an independent Gemini web account."""

    def __init__(self, current_browser: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("添加或更新 Gemini 账号")
        self.setModal(True)
        self.setFixedWidth(400)
        self.setStyleSheet(DARK_DIALOG_STYLE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        hint = QLabel(
            "请输入 Google 邮箱和浏览器账号序号。默认账号填 0，网址含 /u/1/ 时填 1。"
            "同一邮箱再次添加会覆盖更新。本机仅保存昵称、邮箱 SHA-256 摘要和序号。"
            "所选浏览器用于全部账号，需加载一次扩展，按设定频率短暂打开后台用量页。"
        )
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self._browser = QComboBox(self)
        self._browser.addItems(bridge_win.BROWSERS)
        idx = self._browser.findText(current_browser)
        if idx >= 0:
            self._browser.setCurrentIndex(idx)
        layout.addWidget(self._browser)

        self._label = QLineEdit(self)
        self._label.setPlaceholderText("显示昵称（最多 16 个字符，如：工作 / 学习）")
        self._label.setMaxLength(16)
        layout.addWidget(self._label)

        self._email = QLineEdit(self)
        self._email.setPlaceholderText("Google 账号完整邮箱")
        layout.addWidget(self._email)

        self._slot = QLineEdit(self)
        self._slot.setPlaceholderText("浏览器账号序号（0–99，默认账号填 0）")
        layout.addWidget(self._slot)

        self._error = QLabel("")
        self._error.setObjectName("error")
        self._error.setWordWrap(True)
        self._error.hide()
        layout.addWidget(self._error)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        cancel_btn = QPushButton("取消", self)
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("绑定并显示扩展", self)
        ok_btn.setObjectName("primary")
        ok_btn.setDefault(True)
        ok_btn.clicked.connect(self._on_submit)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)

        self._label.setFocus()

    def _show_err(self, text: str) -> None:
        self._error.setText(text)
        self._error.show()

    def _on_submit(self) -> None:
        raw_slot = self._slot.text().strip()
        try:
            slot_num = int(raw_slot)
        except ValueError:
            self._show_err("账号序号应为 0 到 99 的整数")
            return
        if not 0 <= slot_num <= 99:
            self._show_err("账号序号应为 0 到 99")
            return

        try:
            bridge_win.bind(
                email=self._email.text(),
                slot=slot_num,
                label=self._label.text(),
                name=self._browser.currentText(),
            )
        except ValueError as exc:
            self._show_err(str(exc))
            return
        except OSError:
            self._show_err("无法保存绑定或注册本机连接器，请检查写入权限")
            return

        gemini_store.clear_snapshot()
        self.accept()


class DiagnoseDialog(QDialog):
    """Diagnostics modal for Gemini browser extension connection."""

    def __init__(self, on_open_extension, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._on_open_extension = on_open_extension
        self.setWindowTitle("Gemini 网页同步诊断")
        self.setModal(True)
        self.setFixedWidth(440)
        self.setStyleSheet(DARK_DIALOG_STYLE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        browser_name = gemini_store.get_browser_name()
        rows = [a for a in gemini_store.load_accounts() if a.enabled]
        connected = gemini_store.is_connected()
        if not rows:
            heading = "未启用网页同步"
        else:
            heading = f"{browser_name} {'扩展已连接' if connected else '扩展未连接'}"

        title_lbl = QLabel(heading)
        title_lbl.setStyleSheet("font-size: 15px; font-weight: 600; color: #FFFFFF;")
        layout.addWidget(title_lbl)

        lines: list[str] = []
        for index, row in enumerate(rows, 1):
            st = row.issue or ("已收到网页数据" if (row.pair and row.pair.source == "web") else "等待同步")
            lines.append(f"• 账号 {index} (u/{row.slot}) · {st}")
        if lines:
            lines.append("")
        lines.append("在同一浏览器用户配置中登录所选账号，至少保留一个普通窗口（可最小化）。若登录顺序改变，请核对用量页的账号序号。")
        lines.append("首次连接请在浏览器扩展管理页开启「开发者模式」，点击「加载已解压的扩展程序」，选择下方 extension 文件夹。更新后请重新加载扩展，再点桌面右上角的刷新按钮。")
        lines.append("")
        lines.append("点击下方按钮可在资源管理器中定位扩展文件夹。")

        info = QLabel("\n".join(lines))
        info.setObjectName("hint")
        info.setWordWrap(True)
        info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(info)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        show_btn = QPushButton("显示扩展文件夹", self)
        show_btn.clicked.connect(self._open_and_close)
        close_btn = QPushButton("关闭", self)
        close_btn.setObjectName("primary")
        close_btn.setDefault(True)
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(show_btn)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def _open_and_close(self) -> None:
        self._on_open_extension()
        self.accept()


class ImportSnapshotDialog(QDialog):
    """Dialog for manually importing Chinese Gemini usage snapshot text."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.parsed_pair: Pair | None = None
        self.setWindowTitle("导入独立 Gemini 用量")
        self.setModal(True)
        self.setFixedWidth(420)
        self.setStyleSheet(DARK_DIALOG_STYLE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        hint = QLabel("请先核对账号。粘贴中文用量页的两个周期，或按示例修改已用百分比和重置时间。")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self._editor = QPlainTextEdit(self)
        self._editor.setFixedHeight(92)
        self._editor.setPlainText(
            "当前用量 已使用 __% 重置时间：__:__\n"
            "每周限额 已使用 __% 重置时间：__月__日__:__"
        )
        layout.addWidget(self._editor)

        self._error = QLabel("")
        self._error.setObjectName("error")
        self._error.setWordWrap(True)
        self._error.hide()
        layout.addWidget(self._error)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        cancel_btn = QPushButton("取消", self)
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("保存快照", self)
        save_btn.setObjectName("primary")
        save_btn.setDefault(True)
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

    def _on_save(self) -> None:
        pair = gemini_store.parse_snapshot_text(self._editor.toPlainText())
        if pair is None:
            self._error.setText("未保存，请检查已用百分比和重置时间格式")
            self._error.show()
            return
        try:
            gemini_store.save_snapshot(pair)
        except OSError:
            self._error.setText("保存失败，请检查本地数据目录写入权限")
            self._error.show()
            return
        self.parsed_pair = pair
        self.accept()
