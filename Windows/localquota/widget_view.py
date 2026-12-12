"""PyQt5 desktop widget faithfully reproducing LocalQuota's dark ring-card UI."""

from __future__ import annotations

import datetime as dt
import math
import os
from functools import lru_cache
from pathlib import Path

try:
    import winreg
except ImportError:  # Offscreen render tests on non-Windows platforms
    winreg = None

from PyQt5.QtCore import QEvent, QFileInfo, QPoint, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
    QPen,
)
from PyQt5.QtWidgets import (
    QApplication,
    QFileIconProvider,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from localquota.models import Limit, Pair, WebAccount, card_titles, visible_cards

COLOR_MINT = QColor(94, 232, 196)     # rgb(0.37, 0.91, 0.77)
COLOR_SKY = QColor(115, 184, 255)     # rgb(0.45, 0.72, 1.00)
COLOR_LAVENDER = QColor(194, 166, 255)  # rgb(0.76, 0.65, 1.00)
COLOR_CLAUDE = QColor(255, 146, 96)
COLOR_WARM = QColor(255, 186, 94)     # rgb(1.00, 0.73, 0.37)
COLOR_LOW = QColor(255, 107, 102)     # rgb(1.00, 0.42, 0.40)

UI_FONT_FAMILY = "Microsoft YaHei UI"


def _make_font(px: float, weight: int = QFont.Normal) -> QFont:
    font = QFont(UI_FONT_FAMILY)
    font.setPixelSize(int(round(px)))
    font.setWeight(weight)
    return font


@lru_cache(maxsize=1)
def _codex_icon() -> QPixmap:
    """Load the logo from the current user's installed Codex package."""
    if winreg is None:
        return QPixmap()
    packages = r"Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages"
    roots = []
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, packages) as key:
            for i in range(winreg.QueryInfoKey(key)[0]):
                name = winreg.EnumKey(key, i)
                if name.startswith("OpenAI.Codex_"):
                    with winreg.OpenKey(key, name) as package:
                        roots.append(Path(winreg.QueryValueEx(package, "PackageRootFolder")[0]))
    except OSError:
        pass
    if not roots:
        try:
            import psutil
            for process in psutil.process_iter(["name", "exe"]):
                if (process.info["name"] or "").lower() == "codex.exe" and process.info["exe"]:
                    roots.extend(p for p in Path(process.info["exe"]).parents if p.name.startswith("OpenAI.Codex_"))
        except (ImportError, OSError):
            pass
    for root in roots:
        icon = root / "assets" / "Square44x44Logo.targetsize-48_altform-unplated.png"
        if icon.is_file():
            return QPixmap(str(icon))
    return QPixmap()


@lru_cache(maxsize=4)
def _installed_icon(kind: str) -> QPixmap:
    if kind == "codex":
        return _codex_icon()
    if winreg is None or kind not in ("antigravity", "claude"):
        return QPixmap()
    app = "Antigravity" if kind == "antigravity" else "Claude"
    for root, subdir in (("LOCALAPPDATA", "Programs/" + app),
                         ("LOCALAPPDATA", app), ("ProgramFiles", app)):
        if os.environ.get(root):
            exe = Path(os.environ[root]) / subdir / (app + ".exe")
            if exe.is_file():
                return QFileIconProvider().icon(QFileInfo(str(exe))).pixmap(64, 64)
    return QPixmap()


class GroupIconWidget(QWidget):
    """Draw the same provider symbol on desktop and in the notification area."""

    def __init__(self, kind: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._kind = kind
        self.setFixedSize(18, 18)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self.draw_icon(p, self._kind)

    @staticmethod
    def draw_icon(p: QPainter, kind: str) -> None:
        icon = _installed_icon(kind)
        if not icon.isNull():
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawPixmap(QRectF(1, 1, 16, 16), icon, QRectF(icon.rect()))
            return
        if kind == "codex":
            # Sleek rounded square badge with ">_" motif
            rect = QRectF(1.5, 1.5, 15.0, 15.0)
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            grad.setColorAt(0.0, QColor(92, 142, 255))
            grad.setColorAt(1.0, QColor(58, 92, 224))
            p.setPen(Qt.NoPen)
            p.setBrush(grad)
            p.drawRoundedRect(rect, 4.2, 4.2)

            pen = QPen(Qt.white, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            p.setPen(pen)
            p.drawLine(QPointF(5.2, 6.2), QPointF(8.0, 9.0))
            p.drawLine(QPointF(8.0, 9.0), QPointF(5.2, 11.8))
            p.drawLine(QPointF(9.4, 11.8), QPointF(12.8, 11.8))

        elif kind == "antigravity":
            gradient = QLinearGradient(1, 6, 17, 12)
            for offset, color in ((0, "#61D5FF"), (0.35, "#81D679"), (0.55, "#FFD067"),
                                  (0.75, "#FF6856"), (1, "#7486FF")):
                gradient.setColorAt(offset, QColor(color))
            path = QPainterPath(QPointF(2.2, 14.8))
            path.cubicTo(5.5, 13.1, 5.7, 3.0, 9, 3.0)
            path.cubicTo(12.3, 3.0, 12.5, 13.1, 15.8, 14.8)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QBrush(gradient), 3, Qt.SolidLine, Qt.RoundCap))
            p.drawPath(path)
        elif kind == "claude":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#DA724E"))
            p.drawRoundedRect(QRectF(1, 1, 16, 16), 4, 4)
            p.setPen(QPen(Qt.white, 1.2, Qt.SolidLine, Qt.RoundCap))
            for i in range(13):
                a = math.tau * i / 13
                r = 6 if i % 3 else 4.7
                p.drawLine(QPointF(9, 9), QPointF(9 + math.cos(a) * r, 9 + math.sin(a) * r))
        else:
            gradient = QLinearGradient(4, 4, 14, 14)
            for offset, color in ((0, "#EC6757"), (0.3, "#FFCE59"),
                                  (0.53, "#58C491"), (0.8, "#539AFF"), (1, "#9D86FF")):
                gradient.setColorAt(offset, QColor(color))
            p.setPen(Qt.NoPen)
            p.setBrush(gradient)
            star = QPainterPath(QPointF(9, 0.5))
            star.quadTo(10, 8, 17.5, 9)
            star.quadTo(10, 10, 9, 17.5)
            star.quadTo(8, 10, 0.5, 9)
            star.quadTo(8, 8, 9, 0.5)
            p.drawPath(star)


class DialWidget(QWidget):
    """Circular remaining-percentage gauge with label and reset countdown."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._limit: Limit | None = None
        self._title: str = ""
        self._color: QColor = COLOR_MINT
        self._now: float = 0.0
        self._dimmed: bool = False
        self.setFixedSize(70, 88)

    def set_data(
        self,
        limit: Limit | None,
        title: str,
        color: QColor,
        now: float,
        dimmed: bool = False,
    ) -> None:
        self._limit = limit
        self._title = title
        self._color = QColor(color)
        self._now = now
        self._dimmed = dimmed
        self.setToolTip(limit.tooltip() if limit else "没有可用的重置时间")
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        if self._dimmed:
            p.setOpacity(0.55)

        pct: float | None = None
        if self._limit is not None and self._limit.valid(self._now):
            pct = max(0.0, min(100.0, self._limit.pct))

        tint = COLOR_LOW if (pct is not None and pct <= 20.0) else self._color

        # Ring geometry (49x49 centered horizontally, top y=2)
        ring_size = 49.0
        stroke = 4.0
        x = (self.width() - ring_size) / 2.0
        y = 2.0
        ring_rect = QRectF(x + stroke / 2.0, y + stroke / 2.0, ring_size - stroke, ring_size - stroke)

        # Track circle
        track_pen = QPen(QColor(255, 255, 255, 26), stroke, Qt.SolidLine, Qt.RoundCap)
        p.setPen(track_pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(ring_rect)

        # Progress arc (clockwise from 12 o'clock)
        if pct is not None and pct > 0:
            frac = pct / 100.0
            span_deg = 360.0 * frac
            if frac >= 0.999:
                arc_pen = QPen(tint, stroke, Qt.SolidLine, Qt.RoundCap)
                p.setPen(arc_pen)
                p.drawEllipse(ring_rect)
            else:
                # Subtle angular gradient matching SwiftUI AngularGradient
                grad = QConicalGradient(ring_rect.center(), 90.0)
                fade = QColor(tint)
                fade.setAlphaF(0.62)
                grad.setColorAt(0.0, tint)
                grad.setColorAt(max(0.01, 1.0 - frac), fade)
                grad.setColorAt(1.0, tint)
                arc_pen = QPen(QBrush(grad), stroke, Qt.SolidLine, Qt.RoundCap)
                p.setPen(arc_pen)
                p.drawArc(ring_rect, int(90 * 16), int(-span_deg * 16))

        # Center percentage text
        pct_text = "—" if pct is None else (self._limit.percentage if self._limit else "—")
        p.setPen(Qt.white)
        p.setFont(_make_font(13.5, QFont.Bold))
        p.drawText(QRectF(x, y, ring_size, ring_size), Qt.AlignCenter, pct_text)

        # Title ("5 小时" / "当前" / "每周")
        p.setPen(QColor(255, 255, 255, 242))
        p.setFont(_make_font(11.0, QFont.DemiBold))
        p.drawText(QRectF(0, 54, self.width(), 16), Qt.AlignHCenter | Qt.AlignVCenter, self._title)

        # Countdown detail ("2时0分后" / "暂无数据")
        detail = self._limit.detail(self._now) if self._limit else "暂无数据"
        p.setPen(QColor(255, 255, 255, 176))
        p.setFont(_make_font(10.5, QFont.Normal))
        p.drawText(QRectF(0, 71, self.width(), 16), Qt.AlignHCenter | Qt.AlignVCenter, detail)


class GroupPanelWidget(QWidget):
    """Single quota column: header icon+title, two rings, and status line."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(150, 134)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 4, 0, 2)
        root.setSpacing(0)

        # Header row
        self._header_wrap = QWidget(self)
        self._header_wrap.setFixedHeight(20)
        header_layout = QHBoxLayout(self._header_wrap)
        header_layout.setContentsMargins(2, 0, 2, 0)
        header_layout.setSpacing(5)
        header_layout.setAlignment(Qt.AlignCenter)

        self._icon = GroupIconWidget("codex", self._header_wrap)
        self._title_label = QLabel(self._header_wrap)
        self._title_label.setFont(_make_font(12.5, QFont.DemiBold))
        self._title_label.setStyleSheet("color: #FFFFFF; background: transparent;")
        self._title_label.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        header_layout.addWidget(self._icon)
        header_layout.addWidget(self._title_label)
        root.addWidget(self._header_wrap)

        root.addSpacing(7)

        # Dials row
        dials_row = QHBoxLayout()
        dials_row.setContentsMargins(3, 0, 3, 0)
        dials_row.setSpacing(4)
        self._short_dial = DialWidget(self)
        self._week_dial = DialWidget(self)
        dials_row.addWidget(self._short_dial)
        dials_row.addWidget(self._week_dial)
        root.addLayout(dials_row)

        root.addSpacing(2)

        # Status line
        self._status_label = QLabel(self)
        self._status_label.setFont(_make_font(10.5, QFont.Medium))
        self._status_label.setAlignment(Qt.AlignCenter)
        self._status_label.setFixedHeight(16)
        root.addWidget(self._status_label)

    def set_data(
        self,
        name: str,
        kind: str,
        color: QColor,
        pair: Pair | None,
        now: float,
        offline: bool = False,
        loading: bool = False,
        issue: str | None = None,
        interval: int = 10,
        last: bool = False,
    ) -> None:
        self._icon._kind = kind
        self._icon.update()

        # Reserve space for the floating refresh button on the rightmost card.
        header_layout = self._header_wrap.layout()
        header_layout.setContentsMargins(2, 0, 26 if last else 2, 0)
        max_title_px = 96 if last else 120
        chosen_font = _make_font(12.5, QFont.DemiBold)
        for px in (12.5, 12.0, 11.5, 11.0):
            cand = _make_font(px, QFont.DemiBold)
            if QFontMetrics(cand).horizontalAdvance(name) <= max_title_px:
                chosen_font = cand
                break
            chosen_font = cand
        self._title_label.setFont(chosen_font)
        fm = QFontMetrics(chosen_font)
        elided_title = fm.elidedText(name, Qt.ElideRight, max_title_px)
        self._title_label.setText(elided_title)
        self._title_label.setToolTip(name if elided_title != name else "")

        dimmed = pair is not None and (offline or bool(issue) or (kind == "gemini" and pair.delayed(now, interval)))
        short_title = "当前" if kind == "gemini" else "5 小时"
        self._short_dial.set_data(pair.short if pair else None, short_title, color, now, dimmed=dimmed)
        self._week_dial.set_data(pair.week if pair else None, "每周", color, now, dimmed=dimmed)

        status_text = self._format_status(name, kind, pair, now, offline, loading, issue, interval)
        stale = False
        if pair is not None:
            stale = pair.delayed(now, interval) if kind == "gemini" else (now - pair.at > 900)
        warn = (issue is not None) or offline or stale
        color_css = "rgb(255, 186, 94)" if warn else "rgba(255, 255, 255, 0.62)"
        self._status_label.setStyleSheet(f"color: {color_css}; background: transparent;")
        sfm = QFontMetrics(self._status_label.font())
        elided_status = sfm.elidedText(status_text, Qt.ElideRight, 146)
        self._status_label.setText(elided_status)
        self._status_label.setToolTip(status_text if elided_status != status_text else "")

    @staticmethod
    def _format_status(
        name: str,
        kind: str,
        pair: Pair | None,
        now: float,
        offline: bool,
        loading: bool,
        issue: str | None,
        interval: int,
    ) -> str:
        if issue == "正在同步…" or (issue and pair is None):
            return issue
        if kind == "claude" and pair is None:
            return "右键设置 Claude Code"
        if kind == "gemini" and pair is None:
            return "右键绑定账号" if name == "Gemini App" else "等待浏览器同步"
        if loading and pair is None:
            return "读取中…"
        if pair is None:
            return "请打开 Antigravity" if offline else "等待 Codex 用量记录"

        t = dt.datetime.fromtimestamp(pair.at)
        today = dt.datetime.fromtimestamp(now).date()
        ts = t.strftime("%H:%M") if t.date() == today else t.strftime("%m/%d %H:%M")
        if issue:
            prefix = "" if pair.source == "web" else "快照 "
            return f"{issue} · {prefix}{ts}"
        if kind == "gemini":
            if pair.source == "web":
                label = "同步延迟 " if pair.delayed(now, interval) else "网页同步 "
            else:
                label = "快照 "
            return label + ts
        return ("离线 · 上次 " if offline else "记录于 ") + ts


class RefreshButton(QWidget):
    """Circular top-right refresh button with smooth spinning animation."""

    clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(28, 28)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("刷新本机记录，并请求已连接的浏览器扩展同步")
        self._pressed = False
        self._hover = False
        self._spinning = False
        self._angle = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._tick)

    def set_spinning(self, spinning: bool) -> None:
        if self._spinning == spinning:
            return
        self._spinning = spinning
        self._angle = 0.0
        if spinning:
            self._timer.start()
        else:
            self._timer.stop()
            self.update()

    def _tick(self) -> None:
        self._angle += 10.0
        if self._angle >= 360:
            self._timer.stop()
            self._angle = 0.0
        self.update()

    def enterEvent(self, _event) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, _event) -> None:
        self._hover = False
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            event.accept()
            self._pressed = True
            self.update()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._pressed:
            self._pressed = False
            self.update()
            if self.rect().contains(event.pos()):
                self.clicked.emit()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        if self._pressed:
            p.translate(1.4, 1.4)
            p.scale(0.9, 0.9)
        bg_alpha = 56 if self._hover else 33
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, bg_alpha))
        p.drawEllipse(QRectF(0.5, 0.5, 27.0, 27.0))

        p.save()
        p.translate(14.0, 14.0)
        p.rotate(self._angle)

        pen = QPen(QColor(255, 255, 255, 242), 1.65, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        arc_rect = QRectF(-4.6, -4.6, 9.2, 9.2)
        # 275-degree arc ending near top-right
        p.drawArc(arc_rect, 40 * 16, -280 * 16)

        # Arrowhead at top-right of the circle
        tip = QPointF(3.6, -2.9)
        p.drawLine(tip, QPointF(1.3, -3.5))
        p.drawLine(tip, QPointF(4.2, -5.2))
        p.restore()


class HorizontalWheelScrollArea(QScrollArea):
    """Frameless transparent scroll area supporting mouse-wheel horizontal scroll."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.NoFrame)
        self.setWidgetResizable(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setStyleSheet(
            """
            QScrollArea { background: transparent; border: none; }
            QScrollArea > QWidget > QWidget { background: transparent; }
            QScrollBar:horizontal {
                height: 4px;
                background: transparent;
                margin: 0px 16px 2px 16px;
            }
            QScrollBar::handle:horizontal {
                background: rgba(255, 255, 255, 0.25);
                border-radius: 2px;
                min-width: 28px;
            }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
                width: 0px;
                background: transparent;
            }
            """
        )

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y() or event.angleDelta().x()
        if delta:
            bar = self.horizontalScrollBar()
            bar.setValue(bar.value() - int(delta * 0.6))
            event.accept()
            return
        super().wheelEvent(event)


class LocalQuotaWindow(QWidget):
    """Main frameless rounded desktop widget window."""

    bring_forward_requested = pyqtSignal()
    refresh_requested = pyqtSignal()
    context_menu_requested = pyqtSignal(QPoint)
    position_changed = pyqtSignal(int, int)

    HEIGHT = 146
    CORNER_RADIUS = 21

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool)
        self.setFixedHeight(self.HEIGHT)

        self._drag_offset: QPoint | None = None

        # Scroll area holding the horizontal row of group panels
        self._scroll = HorizontalWheelScrollArea(self)
        self._scroll.setGeometry(0, 0, 508, self.HEIGHT)
        self._scroll.viewport().installEventFilter(self)

        self._container = QWidget()
        self._container.setAttribute(Qt.WA_TranslucentBackground, True)
        self._row = QHBoxLayout(self._container)
        self._row.setContentsMargins(12, 6, 12, 6)
        self._row.setSpacing(8)
        self._row.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        self._scroll.setWidget(self._container)

        # Floating top-right refresh button
        self._refresh_btn = RefreshButton(self)
        self._refresh_btn.clicked.connect(self.bring_forward_requested.emit)
        self._refresh_btn.clicked.connect(self.refresh_requested.emit)

        # Floating bottom-right toast pill
        self._toast = QLabel(self)
        self._toast.setFont(_make_font(11.0, QFont.Medium))
        self._toast.setAlignment(Qt.AlignCenter)
        self._toast.setStyleSheet(
            """
            QLabel {
                color: #FFFFFF;
                background-color: rgba(46, 46, 46, 238);
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 12px;
                padding: 4px 10px;
            }
            """
        )
        self._toast.hide()

        self._panels: list[QWidget] = []
        self._dividers: list[QFrame] = []
        self._update_overlay_positions()

    def target_width(self, columns: int) -> int:
        return columns * 167 + 7

    def render_state(
        self,
        *,
        codex: Pair | None,
        antigravity: Pair | None,
        online: bool,
        busy: bool,
        bound: bool,
        standalone: Pair | None,
        accounts: list[WebAccount],
        interval: int,
        now: float,
        requested: bool,
        notice: str,
        statuses: dict | None = None,
        selection: list[str] | None = None,
        claude: Pair | None = None,
    ) -> None:
        cards = card_titles(accounts)
        visible = visible_cards(cards, selection)
        keys = [key for key in cards if key in visible]
        width = self.target_width(min(4, len(keys)))
        if self.width() != width:
            old_right = self.x() + self.width()
            screen = QApplication.screenAt(self.frameGeometry().center()) or self.screen()
            self.setFixedWidth(width)
            if self.isVisible() and screen:
                area = screen.availableGeometry()
                x = max(area.left(), min(old_right - width, area.right() + 1 - width))
                self.move(x, self.y())
                self.position_changed.emit(x, self.y())

        rows = {"web:" + row.account: row for row in accounts if row.enabled}
        values = {"codex": codex, "antigravity": antigravity, "claude": claude,
                  "gemini": None if bound else standalone}
        colors = {"codex": COLOR_MINT, "antigravity": COLOR_SKY, "gemini": COLOR_LAVENDER,
                  "claude": COLOR_CLAUDE}
        self._ensure_panel_count(len(keys))
        for index, (panel, key) in enumerate(zip(self._panels, keys)):
            row = rows.get(key)
            kind = "gemini" if row else key
            last = index == len(keys) - 1 or index >= 3
            name = cards[key]
            issue = None
            if row:
                issue = (statuses or {}).get(row.account) or row.issue
            elif key == "gemini" and bound:
                issue = "绑定异常 · 请检查配置"
            elif key == "antigravity" and not last:
                name = "Gemini · Antigravity"
            panel.set_data(
                name=name, kind=kind, color=colors[kind],
                pair=row.pair if row else values[key], now=now,
                offline=key == "antigravity" and not online,
                loading=busy and key in ("codex", "antigravity"),
                issue=issue, interval=interval, last=last,
            )

        self._container.setFixedSize(self.target_width(len(keys)), self.HEIGHT)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded if len(keys) > 4 else Qt.ScrollBarAlwaysOff)
        self._scroll.setGeometry(0, 0, width, self.HEIGHT)

        self._refresh_btn.set_spinning(requested)
        self._refresh_btn.setToolTip(notice or "刷新本机记录和网页额度")
        self._toast.hide()

        self._update_overlay_positions()
        self.update()

    def _ensure_panel_count(self, count: int) -> None:
        if len(self._panels) == count:
            return
        while self._row.count():
            item = self._row.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self._panels.clear()
        self._dividers.clear()

        for i in range(count):
            if i > 0:
                div = QFrame(self._container)
                div.setFixedSize(1, 115)
                div.setStyleSheet("background-color: rgba(255, 255, 255, 0.14); border: none;")
                self._row.addWidget(div)
                self._dividers.append(div)
            panel = GroupPanelWidget(self._container)
            self._row.addWidget(panel)
            self._panels.append(panel)

    def _update_overlay_positions(self) -> None:
        self._refresh_btn.move(self.width() - self._refresh_btn.width() - 6, 6)
        self._refresh_btn.raise_()
        if self._toast.isVisible():
            self._toast.move(
                self.width() - self._toast.width() - 10,
                self.HEIGHT - self._toast.height() - 6,
            )
            self._toast.raise_()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._scroll.setGeometry(0, 0, self.width(), self.HEIGHT)
        self._update_overlay_positions()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        path = QPainterPath()
        path.addRoundedRect(rect, self.CORNER_RADIUS, self.CORNER_RADIUS)

        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, QColor(27, 36, 43, 245))   # 0.105, 0.14, 0.17 @ 96%
        grad.setColorAt(1.0, QColor(17, 19, 26, 245))   # 0.065, 0.073, 0.102 @ 96%
        p.fillPath(path, grad)

        p.setPen(QPen(QColor(255, 255, 255, 43), 1.0))  # white @ 0.17
        p.drawPath(path)

    def eventFilter(self, watched, event) -> bool:
        if watched is self._scroll.viewport():
            if event.type() == QEvent.MouseButtonPress:
                if event.button() == Qt.LeftButton:
                    self._drag_offset = event.globalPos() - self.frameGeometry().topLeft()
                    return False
                if event.button() == Qt.RightButton:
                    self.context_menu_requested.emit(event.globalPos())
                    return True
            elif event.type() == QEvent.MouseMove and self._drag_offset is not None:
                if event.buttons() & Qt.LeftButton:
                    self.move(event.globalPos() - self._drag_offset)
                    return True
            elif event.type() == QEvent.MouseButtonRelease and self._drag_offset is not None:
                self._drag_offset = None
                self.bring_forward_requested.emit()
                self.position_changed.emit(self.x(), self.y())
                return False
        return super().eventFilter(watched, event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()
            return
        if event.button() == Qt.RightButton:
            self.context_menu_requested.emit(event.globalPos())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.LeftButton):
            self.move(event.globalPos() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._drag_offset is not None:
            self._drag_offset = None
            self.bring_forward_requested.emit()
            self.position_changed.emit(self.x(), self.y())
            event.accept()
            return
        super().mouseReleaseEvent(event)
