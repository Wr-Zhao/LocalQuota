"""Main PyQt5 application controller, system tray, and refresh orchestrator for Windows."""

from __future__ import annotations

import ctypes
import json
from functools import lru_cache
import os
import subprocess
import sys
import time
import uuid
import webbrowser
from pathlib import Path
from typing import Any

from PyQt5.QtCore import QFileSystemWatcher, QObject, QPoint, QRectF, Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
)

from localquota import bridge_win, claude_status, gemini_store, startup_win, usage_win
from localquota.dialogs import (
    DARK_DIALOG_STYLE,
    BindAccountDialog,
    DiagnoseDialog,
    ImportSnapshotDialog,
)
from localquota.models import Pair, WebAccount, card_titles, reconcile_cards, visible_cards
from localquota.paths import extension_dir
from localquota.widget_view import COLOR_LOW, COLOR_MINT, GroupIconWidget, LocalQuotaWindow

DARK_MENU_STYLE = """
QMenu {
    background-color: #1B2129;
    color: #E6EDF3;
    border: 1px solid #30363D;
    border-radius: 8px;
    padding: 5px 4px;
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
}
QMenu::item {
    padding: 5px 22px 5px 14px;
    border-radius: 5px;
}
QMenu::item:selected {
    background-color: #1F6FEB;
    color: #FFFFFF;
}
QMenu::item:disabled {
    color: #8B949E;
    background-color: transparent;
}
QMenu::separator {
    height: 1px;
    background: rgba(255, 255, 255, 0.12);
    margin: 4px 8px;
}
"""


PERIODS = {"short": "短周期（5 小时或当前）", "week": "每周", "both": "短周期 / 每周"}


def _load_claude(now: float) -> Pair | None:
    try:
        with claude_status.cache_path().open("rb") as cache:
            raw = cache.read(4096)
        if len(raw) >= 4096:
            return None
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("source") != "claude":
            return None
        if type(data.get("at")) not in (int, float) or not 0 <= now - data["at"] <= 604800:
            return None
        limits = [data[k] for k in ("short", "week") if data.get(k) is not None]
        if limits and all(isinstance(lim, dict)
                          and type(lim.get("pct")) in (float, int) and 0 <= lim["pct"] <= 100
                          and type(lim.get("reset")) in (float, int) and 0 < lim["reset"] < 1e11
                          for lim in limits):
            return Pair.from_dict(data)
    except (OSError, ValueError, OverflowError, RecursionError):
        pass
    return None


@lru_cache(maxsize=128)
def _build_tray_icon(kind: str, percentages: tuple[int | None, ...] = ()) -> QIcon:
    """Windows exposes a small square. Draw the provider and one or two quota bars."""
    icon = QIcon()
    for size in (16, 24, 32, 48):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(size / 18, size / 18)
        p.save()
        if percentages:
            p.translate(1.3, -0.5)
            p.scale(0.86, 0.86)
        GroupIconWidget.draw_icon(p, kind)
        p.restore()
        for i, pct in enumerate(percentages):
            width = 18 / len(percentages) - 1
            x = 0.5 + i * (width + 1)
            p.fillRect(QRectF(x, 15.3, width, 2.2), QColor(118, 126, 138))
            if pct is not None:
                p.fillRect(QRectF(x, 15.3, max(1, width * pct / 100), 2.2),
                           COLOR_LOW if pct <= 20 else COLOR_MINT)
        p.end()
        icon.addPixmap(pm)
    return icon


class UsageWorker(QThread):
    """Background thread collecting Codex and Antigravity local usage."""

    finished_reading = pyqtSignal(int, object)

    def __init__(self, generation: int, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._generation = generation

    def run(self) -> None:
        try:
            data = usage_win.collect_all()
        except Exception:
            data = {"codex": None, "gemini": None}
        self.finished_reading.emit(self._generation, data)


class LocalQuotaController(QObject):
    """Coordinates state, background refresh, desktop window, and system tray."""

    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self._app = app
        self._settings = startup_win.load_settings()

        self.interval: int = gemini_store.get_interval()
        self.accounts: list[WebAccount] = gemini_store.load_accounts()
        self.bound: bool = gemini_store.is_bound()
        self.standalone: Pair | None = None if self.bound else gemini_store.load_snapshot()
        self.cx: Pair | None = None
        self.ag: Pair | None = None
        self.online: bool = False
        self._pending_local = False
        self._target = None
        self._request_id = None
        self._web_status = {}
        self.busy: bool = False
        self.requested: bool = False
        self.notice: str = ""
        self.now: float = time.time()
        self.top: bool = bool(self._settings.get("always_on_top", False))
        self.claude = _load_claude(self.now)
        self._trays: dict[str, QSystemTrayIcon] = {}
        self._settings.setdefault("tray_cards", ["codex"] if self._settings.get("show_tray", True) else [])
        self._settings.setdefault("visible_cards", [])
        self._settings.setdefault("tray_period", "short")
        if not isinstance(self._settings["tray_period"], str) or self._settings["tray_period"] not in PERIODS:
            self._settings["tray_period"] = "short"

        self._generation = 0
        self._worker: UsageWorker | None = None
        self._manual_step = 0
        self._manual_start = 0.0
        self._manual_web = False

        # Desktop widget window
        self.win = LocalQuotaWindow()
        self.win.bring_forward_requested.connect(self._bring_forward)
        self.win.refresh_requested.connect(self.manual_refresh)
        self.win.context_menu_requested.connect(self._show_context_menu)
        self.win.position_changed.connect(self._on_position_changed)
        self._apply_window_flags(initial=True)
        self._render()
        self._restore_or_place_window()
        self.win.show()

        # Timers
        directory = gemini_store.store_dir()
        directory.mkdir(parents=True, exist_ok=True)
        self._cache_watch = QFileSystemWatcher([str(directory)], self)
        self._cache_timer = QTimer(self)
        self._cache_timer.setSingleShot(True)
        self._cache_timer.timeout.connect(self._cache_changed)
        self._cache_watch.directoryChanged.connect(lambda _: self._cache_timer.start(150))
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(60_000)
        self._poll_timer.timeout.connect(self.refresh)
        self._poll_timer.start()

        self._manual_timer = QTimer(self)
        self._manual_timer.setSingleShot(True)
        self._manual_timer.timeout.connect(self._manual_check_tick)

        self._watchdog_timer = QTimer(self)
        self._watchdog_timer.setSingleShot(True)
        self._watchdog_timer.timeout.connect(self._on_refresh_timeout)

        self._notice_timer = QTimer(self)
        self._notice_timer.setSingleShot(True)
        self._notice_timer.timeout.connect(self._clear_notice)

        # React to display changes
        self._app.screenAdded.connect(lambda _s: self._ensure_on_screen())
        self._app.screenRemoved.connect(lambda _s: self._ensure_on_screen())

        # Initial load
        self.refresh()

    @property
    def active_accounts(self) -> list[WebAccount]:
        return [a for a in self.accounts if a.enabled]

    def _bring_forward(self) -> None:
        self.win.raise_()
        self.win.activateWindow()

    def _apply_window_flags(self, initial: bool = False) -> None:
        pos = self.win.pos()
        flags = Qt.FramelessWindowHint | Qt.Tool
        if self.top:
            flags |= Qt.WindowStaysOnTopHint
        self.win.setWindowFlags(flags)
        if not initial:
            self.win.move(pos)
            self.win.show()
            self.win.raise_()

    def _restore_or_place_window(self) -> None:
        saved_x = self._settings.get("x")
        saved_y = self._settings.get("y")
        if isinstance(saved_x, int) and isinstance(saved_y, int):
            self.win.move(saved_x, saved_y)
            if self._is_window_on_any_screen():
                return
        self.place_top_right()

    def _is_window_on_any_screen(self) -> bool:
        rect = self.win.frameGeometry()
        for screen in self._app.screens():
            if screen.availableGeometry().intersects(rect):
                return True
        return False

    def _ensure_on_screen(self) -> None:
        if not self._is_window_on_any_screen():
            self.place_top_right()

    def place_top_right(self) -> None:
        screen = self._app.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        x = avail.right() - self.win.width() - 24
        y = avail.top() + 24
        self.win.move(x, y)
        self._on_position_changed(x, y)

    def _on_position_changed(self, x: int, y: int) -> None:
        self._settings["x"] = int(x)
        self._settings["y"] = int(y)
        self._save_settings_safe()

    def _save_settings_safe(self) -> None:
        try:
            startup_win.save_settings(self._settings)
        except OSError:
            pass

    def _render(self) -> None:
        cards = card_titles(self.accounts)
        selection = self._settings["visible_cards"]
        if selection != ["*"]:
            selection = sorted(reconcile_cards(cards, selection))
        tray = sorted(reconcile_cards(cards, self._settings["tray_cards"]))
        if selection != self._settings["visible_cards"] or tray != self._settings["tray_cards"]:
            self._settings.update(visible_cards=selection, tray_cards=tray, show_tray=bool(tray))
            self._save_settings_safe()
        self.win.render_state(
            selection=selection, claude=self.claude,
            codex=self.cx,
            antigravity=self.ag,
            online=self.online,
            busy=self.busy,
            bound=self.bound,
            standalone=self.standalone,
            accounts=self.accounts,
            interval=self.interval,
            now=self.now,
            requested=self.requested,
            notice=self.notice,
            statuses={row.account: self._account_status(row) for row in self.accounts},
        )
        self._update_tray(cards, tray)

    def _account_status(self, row: WebAccount) -> str | None:
        updated = max(row.issue_at, row.pair.at if row.pair else 0)
        if self.requested and self._manual_web and self._target in (None, row.account):
            if updated < self._manual_start:
                return "正在同步…"
        message, since = self._web_status.get(row.account, (None, 0))
        return message if updated < since else None

    def _update_tray(self, cards: dict[str, str], selected: list[str]) -> None:
        for key in self._trays.keys() - set(selected):
            tray = self._trays.pop(key)
            tray.hide()
            tray.deleteLater()
        rows = {"web:" + row.account: row for row in self.active_accounts}
        values = {"codex": self.cx, "antigravity": self.ag, "claude": self.claude,
                  "gemini": self.standalone if not self.bound else None}
        period = self._settings["tray_period"]
        for key, name in cards.items():
            if key not in selected:
                continue
            tray = self._trays.get(key)
            if tray is None:
                tray = self._trays[key] = QSystemTrayIcon(self)
                tray.activated.connect(self._on_tray_activated)
            row = rows.get(key)
            kind = "gemini" if row else key
            pair = row.pair if row else values[key]
            windows = []
            if period != "week":
                windows.append(("当前" if kind == "gemini" else "5 小时", pair.short if pair else None))
            if period != "short":
                windows.append(("每周", pair.week if pair else None))
            percentages = tuple(round(lim.pct) if lim and lim.valid(self.now) and 0 <= lim.pct <= 100 else None
                                for _, lim in windows)
            tray.setIcon(_build_tray_icon(kind, percentages))
            lines = [f"LocalQuota · {name}"]
            lines.extend(f"{title}剩余 {lim.summary(self.now) if lim else '—'}" for title, lim in windows)
            if key == "antigravity" and not self.online:
                lines.append("离线")
            elif row:
                issue = self._account_status(row) or row.issue
                if issue:
                    lines.append(issue)
                elif pair and pair.delayed(self.now, self.interval):
                    lines.append("同步延迟")
            elif key == "claude" and pair is None:
                lines.append("等待 Claude Code 额度")
            tray.setToolTip("\n".join(lines))
            if not tray.isVisible():
                tray.show()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._ensure_on_screen()
            self.win.show()
            self.win.raise_()
            self.win.activateWindow()
        elif reason == QSystemTrayIcon.Context:
            from PyQt5.QtGui import QCursor

            self._show_context_menu(QCursor.pos(), include_summary=True)

    # ------------------------------------------------------------------
    # Refresh & Manual Sync
    # ------------------------------------------------------------------
    def _cache_changed(self):
        self.accounts = gemini_store.load_accounts()
        self.bound = gemini_store.is_bound()
        self.now = time.time()
        self.claude = _load_claude(self.now)
        self._render()

    def _replay_local(self):
        if self._pending_local:
            self._pending_local = False
            self.refresh()

    def refresh(self) -> None:
        if self.busy:
            return
        self._generation += 1
        round_id = self._generation
        self.busy = True
        self.now = time.time()
        self.claude = _load_claude(self.now)
        self._render()

        self._watchdog_timer.start(21_000)
        worker = UsageWorker(round_id, self)
        worker.finished_reading.connect(self._on_refresh_done)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    def _on_refresh_timeout(self) -> None:
        if not self.busy:
            return
        self._generation += 1
        self.busy = False
        self.online = False
        self._render()

        self._replay_local()

    def _on_refresh_done(self, round_id: int, data: dict[str, Any]) -> None:
        if round_id != self._generation:
            return
        self._watchdog_timer.stop()
        self.accounts = gemini_store.load_accounts()
        self.bound = gemini_store.is_bound()
        if not self.bound:
            self.standalone = gemini_store.load_snapshot()
        else:
            self.standalone = None

        cx_pair = Pair.from_dict(data.get("codex")) if isinstance(data, dict) else None
        ag_pair = Pair.from_dict(data.get("gemini")) if isinstance(data, dict) else None
        if cx_pair is not None:
            self.cx = cx_pair
        self.online = ag_pair is not None
        if ag_pair is not None:
            self.ag = ag_pair
        self.now = time.time()
        self.busy = False
        self._render()

        self._replay_local()

    @staticmethod
    def _browser_executable(browser):
        names = {"Chrome": ("chrome.exe", "google/chrome/"),
                 "Chrome Beta": ("chrome.exe", "google/chrome beta/"),
                 "Chrome Canary": ("chrome.exe", "google/chrome sxs/"),
                 "Chromium": ("chrome.exe", "chromium/"), "Edge": ("msedge.exe", ""),
                 "Brave": ("brave.exe", ""), "Arc": ("arc.exe", "")}
        name, component = names.get(browser, ("", ""))
        if not name:
            return None
        try:
            import psutil
        except ImportError:
            raise RuntimeError("请切换到浏览器窗口以连接扩展")
        for proc in psutil.process_iter(["name", "exe"]):
            path = proc.info["exe"] or ""
            if (proc.info["name"] or "").lower() == name and component in Path(path).as_posix().lower():
                return path
        return None

    def manual_refresh(self, account=None) -> None:
        if isinstance(account, bool):
            account = None
        if self.requested and time.time() - self._manual_start < 3:
            return
        self._target = account
        targets = [row for row in self.active_accounts if account in (None, row.account)]
        for row in targets:
            self._web_status.pop(row.account, None)
        self.requested = True
        self._manual_start = time.time()
        self._manual_step = 1
        self._manual_web = bool(targets)

        self.notice = "正在刷新…"
        if self._manual_web:
            try:
                browser = gemini_store.get_browser_name()
                wake = not bridge_win.is_watch_connected()
                self._waking = wake
                exe = self._browser_executable(browser) if wake else None
                if wake and not exe:
                    raise RuntimeError(f"请先打开 {browser}")
                self._request_id = str(uuid.uuid4())
                payload = {"id": self._request_id}
                if account:
                    payload["account"] = account
                if wake:
                    payload["wakeSlot"] = targets[0].slot
                bridge_win.save(gemini_store.store_dir() / "refresh.request", payload)
                if wake:
                    url = f"https://gemini.google.com/u/{targets[0].slot}/usage?hl=zh-CN#lq-sync={self._request_id}"
                    info = subprocess.STARTUPINFO()
                    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                    info.wShowWindow = 4  # SW_SHOWNOACTIVATE
                    subprocess.Popen([exe, url], startupinfo=info)
                self.notice = "正在请求同步…"
            except (OSError, RuntimeError) as exc:
                self.notice = str(exc) if isinstance(exc, RuntimeError) else "无法发送同步请求"
                self._manual_web = False
                for row in targets:
                    self._web_status[row.account] = (self.notice, self._manual_start)

        self._notice_timer.stop()
        self._render()
        self._pending_local = self.busy
        self.refresh()
        self._manual_timer.start(1000)

    def _manual_check_tick(self) -> None:
        web = self._manual_web
        start = self._manual_start
        step = self._manual_step
        if web:
            self.accounts = gemini_store.load_accounts()
        active = [r for r in self.active_accounts if self._target in (None, r.account)]
        count = len(active)
        pending = [row for row in active if row.issue_at < start and (not row.pair or row.pair.at < start)]
        failed = [row for row in active if row.issue_at >= start and (not row.pair or row.issue_at >= row.pair.at)]
        ack_path = gemini_store.store_dir() / "refresh.ack"
        try:
            ack = start if json.loads(ack_path.read_bytes()).get("id") == self._request_id else 0
        except (OSError, ValueError, AttributeError):
            ack = 0.0

        if (
            web
            and pending
            and (step < (20 if getattr(self, "_waking", False) else 3) or (ack >= start - 0.1 and step < min(360, 85 * max(1, count))))
        ):
            self._manual_step += 1
            self._render()
            self._manual_timer.start(1000)
            return

        self.now = time.time()
        if not web or count == 0:
            self.notice = "已检查本机记录"
        elif not pending and not failed:
            self.notice = "已同步"
        elif ack < start - 0.1:
            self.notice = "扩展未连接 · 右键查看"
        else:
            self.notice = (failed[0].issue if failed and failed[0].issue else None) or "部分账号未更新"
        if web:
            for row in pending:
                message = "扩展未连接 · 右键查看" if not ack else "网页同步超时"
                self._web_status[row.account] = (message, start)
        self.requested = False
        self._render()
        self._notice_timer.start(3000)

    def _clear_notice(self) -> None:
        self.notice = ""
        self._render()

    # ------------------------------------------------------------------
    # Context Menu & Actions
    # ------------------------------------------------------------------
    def _build_menu(self, include_summary: bool = False) -> QMenu:
        menu = QMenu()
        menu.setStyleSheet(DARK_MENU_STYLE)

        if include_summary:
            now = time.time()

            def _add_summary(title: str, pair: Pair | None, period: str = "5 小时", note: str | None = None) -> None:
                short_txt = pair.short.summary(now) if (pair and pair.short) else "—"
                week_txt = pair.week.summary(now) if (pair and pair.week) else "—"
                suffix = f" · {note}" if note else ""
                act = QAction(f"{title}  {period} {short_txt} · 每周 {week_txt}{suffix}", menu)
                act.setEnabled(False)
                menu.addAction(act)

            _add_summary("Codex", self.cx)
            _add_summary("Antigravity", self.ag, note=None if self.online else "离线")
            if not self.bound and self.standalone is not None:
                _add_summary("Gemini App", self.standalone, period="当前", note="快照")
            for row in self.active_accounts:
                parts = []
                if row.issue:
                    parts.append(row.issue)
                if row.pair is not None and row.pair.source != "web":
                    parts.append("快照")
                if row.pair is not None and row.pair.delayed(now, self.interval):
                    parts.append("同步延迟")
                _add_summary(
                    "Gemini · " + row.label,
                    row.pair,
                    period="当前",
                    note=" · ".join(parts) if parts else None,
                )
            if "claude" in self._trays or "claude" in visible_cards(card_titles(self.accounts), self._settings["visible_cards"]):
                _add_summary("Claude", self.claude)
            menu.addSeparator()

        act_refresh = menu.addAction("立即刷新")
        act_refresh.triggered.connect(self.manual_refresh)

        act_pin = menu.addAction("取消置顶" if self.top else "窗口置顶")
        act_pin.triggered.connect(self._toggle_pin)

        act_place = menu.addAction("移到右上角")
        act_place.triggered.connect(self.place_top_right)

        menu.addSeparator()

        self._add_display_menus(menu)

        act_login = menu.addAction("开机登录时启动")
        act_login.setCheckable(True)
        act_login.setChecked(startup_win.is_login_enabled())
        act_login.triggered.connect(self._toggle_login)

        interval_menu = menu.addMenu("网页同步频率")
        interval_menu.setStyleSheet(DARK_MENU_STYLE)
        for minutes in (3, 5, 10, 15, 30, 0):
            label = "仅手动" if minutes == 0 else f"每 {minutes} 分钟"
            act = interval_menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(self.interval == minutes)
            act.triggered.connect(lambda _checked=False, m=minutes: self._set_interval(m))

        menu.addSeparator()

        act_ag = menu.addAction("打开 Antigravity")
        act_ag.triggered.connect(self._open_antigravity)

        menu.addAction("设置 Claude Code…").triggered.connect(self._claude_setup)

        act_bind = menu.addAction("添加或更新 Gemini 账号…")
        act_bind.triggered.connect(self._bind_web_account)

        if self.accounts:
            for row in self.accounts:
                act = menu.addAction(f"同步 · {row.label}  (u/{row.slot})")
                act.setCheckable(True)
                act.setChecked(row.enabled)
                act.triggered.connect(lambda _c=False, k=row.account: self._toggle_account(k))

            single = menu.addMenu("仅刷新此账号")
            for row in self.active_accounts:
                single.addAction(row.label).triggered.connect(lambda _, key=row.account: self.manual_refresh(key))

            remove_menu = menu.addMenu("移除 Gemini 账号")
            remove_menu.setStyleSheet(DARK_MENU_STYLE)
            for row in self.accounts:
                act = remove_menu.addAction(row.label)
                act.triggered.connect(lambda _c=False, k=row.account: self._remove_account(k))

        act_diag = menu.addAction("Gemini 网页同步诊断…")
        act_diag.triggered.connect(self._show_diagnose)

        act_ext = menu.addAction("在资源管理器中显示浏览器扩展")
        act_ext.triggered.connect(self._show_extension_folder)

        if self.bound:
            act_disc = menu.addAction("停用同步并移除所有账号…")
            act_disc.triggered.connect(self._disconnect_all)
        else:
            act_import = menu.addAction("导入 Gemini 用量快照…")
            act_import.triggered.connect(self._import_snapshot)
            act_clear = menu.addAction("清除 Gemini 快照")
            act_clear.triggered.connect(self._clear_snapshot)

        act_web = menu.addAction("查看 Gemini 网页用量（核对账号）")
        act_web.triggered.connect(self._open_gemini_web)

        menu.addSeparator()

        act_quit = menu.addAction("退出小组件")
        act_quit.triggered.connect(self._quit)
        return menu

    def _show_context_menu(self, global_pos: QPoint, include_summary: bool = False) -> None:
        menu = self._build_menu(include_summary=include_summary)
        menu.exec_(global_pos)

    def _toggle_pin(self) -> None:
        self.top = not self.top
        self._settings["always_on_top"] = self.top
        self._save_settings_safe()
        self._apply_window_flags(initial=False)

    def _add_display_menus(self, menu: QMenu) -> None:
        cards = card_titles(self.accounts)
        visible = visible_cards(cards, self._settings["visible_cards"])
        selected = set(self._settings["tray_cards"])
        desktop = menu.addMenu("显示内容")
        tray = menu.addMenu("系统托盘显示")
        for key, name in cards.items():
            icon = _build_tray_icon("gemini" if key.startswith("web:") else key)
            act = desktop.addAction(icon, "只看 " + name)
            act.triggered.connect(lambda _checked, k=key: self._set_cards({k}))
            act = tray.addAction(name)
            act.setCheckable(True)
            act.setChecked(key in selected)
            act.triggered.connect(lambda _checked, k=key: self._set_tray(selected ^ {k}))
        desktop.addSeparator()
        desktop.addAction("自由组合").setEnabled(False)
        for key, name in cards.items():
            act = desktop.addAction(name)
            act.setCheckable(True)
            act.setChecked(key in visible)
            act.setEnabled(visible != {key})
            act.triggered.connect(lambda _checked, k=key: self._set_cards(visible ^ {k}))
        desktop.addSeparator()
        desktop.addAction("显示全部").triggered.connect(lambda: self._set_cards(set(cards)))
        desktop.addAction("恢复默认（收起 Claude）").triggered.connect(
            lambda: self._set_cards(set(cards) - {"claude"}))
        tray.addAction("全部隐藏").triggered.connect(lambda: self._set_tray(set()))
        tray.addSeparator()
        tray.addAction("显示周期").setEnabled(False)
        for period, title in PERIODS.items():
            act = tray.addAction(title)
            act.setCheckable(True)
            act.setChecked(period == self._settings["tray_period"])
            act.triggered.connect(lambda _checked, p=period: self._set_tray(selected, p))

    def _set_cards(self, ids: set[str]) -> None:
        cards = set(card_titles(self.accounts))
        chosen = cards & ids
        if not chosen:
            return
        if chosen == cards:
            selection = ["*"]
        elif chosen == cards - {"claude"}:
            selection = []
        else:
            selection = sorted(chosen)
        self._settings["visible_cards"] = selection
        self._save_settings_safe()
        self._render()

    def _set_tray(self, ids: set[str], period: str | None = None) -> None:
        if period in PERIODS:
            self._settings["tray_period"] = period
        self._settings.update(tray_cards=sorted(ids), show_tray=bool(ids))
        self._save_settings_safe()
        self._render()

    def _claude_setup(self) -> None:
        box = QMessageBox(self.win)
        box.setWindowTitle("接入 Claude Code 额度")
        box.setText("接入会在 Claude Code 的 settings.json 中添加 statusLine，不覆盖已有的自定义状态栏。"
                    "收到回复且账号提供额度后，仅在本机保存剩余额度、重置时间和记录时间。"
                    "断开会移除此设置并清除 Claude 缓存。")
        box.setStyleSheet(DARK_DIALOG_STYLE)
        connect = box.addButton("接入", QMessageBox.AcceptRole)
        cancel = box.addButton("取消", QMessageBox.RejectRole)
        disconnect = box.addButton("断开接入", QMessageBox.DestructiveRole)
        box.setDefaultButton(cancel)
        box.exec_()
        if box.clickedButton() not in (connect, disconnect):
            return
        enable = box.clickedButton() is connect
        try:
            message = claude_status.configure(enable)
        except ValueError as error:
            self._show_error(str(error))
            return
        except OSError:
            self._show_error("无法更新 Claude Code 设置，请检查文件权限。")
            return
        if enable:
            self._set_cards(visible_cards(card_titles(self.accounts), self._settings["visible_cards"]) | {"claude"})
        self._cache_changed()
        QMessageBox.information(self.win, "Claude Code", message)

    def _toggle_login(self) -> None:
        try:
            startup_win.set_login_enabled(not startup_win.is_login_enabled())
        except OSError:
            self._show_error("无法修改开机启动项，请检查当前用户注册表权限。")

    def _set_interval(self, minutes: int) -> None:
        try:
            gemini_store.set_interval(minutes)
            self.interval = minutes
            self._render()
        except OSError:
            self._show_error("暂时无法保存同步频率。")

    def _open_antigravity(self) -> None:
        local_app = os.environ.get("LOCALAPPDATA", "")
        prog_files = os.environ.get("ProgramFiles", "")
        candidates = [
            Path(local_app) / "Programs" / "Antigravity" / "Antigravity.exe",
            Path(local_app) / "Antigravity" / "Antigravity.exe",
            Path(prog_files) / "Antigravity" / "Antigravity.exe",
        ]
        for exe in candidates:
            if exe.exists():
                subprocess.Popen([str(exe)])
                return
        self._show_error("未找到 Antigravity 安装程序，请确认已经安装。")

    def _open_gemini_web(self) -> None:
        slot = self.active_accounts[0].slot if self.active_accounts else 0
        webbrowser.open(f"https://gemini.google.com/usage?authuser={slot}")

    def _show_extension_folder(self) -> None:
        ext = extension_dir()
        if ext.exists():
            subprocess.Popen(["explorer.exe", f"/select,{ext}"])
        else:
            self._show_error(f"未找到扩展文件夹：{ext}")

    def _reload_accounts(self) -> None:
        self.bound = gemini_store.is_bound()
        self.accounts = gemini_store.load_accounts()
        if self.bound:
            self.standalone = None
        self._render()
        self._ensure_on_screen()
        self.refresh()

    def _bind_web_account(self) -> None:
        dlg = BindAccountDialog(gemini_store.get_browser_name(), self.win)
        if dlg.exec_() == dlg.Accepted:
            self.standalone = None
            self._reload_accounts()
            self._show_extension_folder()

    def _toggle_account(self, key: str) -> None:
        try:
            bridge_win.change("--toggle", key)
            self._reload_accounts()
        except Exception:
            self._show_error("切换账号状态失败。")

    def _remove_account(self, key: str) -> None:
        try:
            bridge_win.change("--remove", key)
            self._reload_accounts()
        except Exception:
            self._show_error("移除账号失败。")

    def _disconnect_all(self) -> None:
        box = QMessageBox(self.win)
        box.setWindowTitle("移除全部账号")
        box.setText("移除所有 Gemini 账号及本机额度缓存，并注销浏览器本机连接器？")
        box.setStyleSheet(DARK_DIALOG_STYLE)
        cancel_btn = box.addButton("取消", QMessageBox.RejectRole)
        confirm_btn = box.addButton("移除全部", QMessageBox.DestructiveRole)
        box.setDefaultButton(cancel_btn)
        box.exec_()
        if box.clickedButton() is confirm_btn:
            try:
                bridge_win.disconnect_all()
                self.standalone = None
                self._reload_accounts()
            except Exception:
                self._show_error("移除账号失败，请检查权限。")

    def _show_diagnose(self) -> None:
        dlg = DiagnoseDialog(self._show_extension_folder, self.win)
        dlg.exec_()

    def _import_snapshot(self) -> None:
        dlg = ImportSnapshotDialog(self.win)
        if dlg.exec_() == dlg.Accepted and dlg.parsed_pair is not None:
            self.standalone = dlg.parsed_pair
            self.now = time.time()
            self._render()

    def _clear_snapshot(self) -> None:
        gemini_store.clear_snapshot()
        self.standalone = None
        self._render()

    def _show_error(self, message: str) -> None:
        box = QMessageBox(self.win)
        box.setWindowTitle("LocalQuota")
        box.setText(message)
        box.setStyleSheet(DARK_DIALOG_STYLE)
        box.exec_()

    def _quit(self) -> None:
        for tray in self._trays.values():
            tray.hide()
        self._app.quit()


def _acquire_single_instance_mutex() -> int | None:
    """Prevent duplicate LocalQuota instances on Windows."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel32.CreateMutexW(None, False, "Local\\LocalQuotaWindowsSingleInstance")
    err = ctypes.get_last_error()
    if err == 183:  # ERROR_ALREADY_EXISTS
        if handle:
            kernel32.CloseHandle(ctypes.c_void_p(handle))
        return None
    return handle


def main() -> int:
    mutex = _acquire_single_instance_mutex()
    if mutex is None:
        return 0

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName("LocalQuota")
    app.setQuitOnLastWindowClosed(False)

    _controller = LocalQuotaController(app)
    try:
        return app.exec_()
    finally:
        if mutex:
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(mutex))


if __name__ == "__main__":
    raise SystemExit(main())
