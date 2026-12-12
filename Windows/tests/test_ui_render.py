"""Offscreen PyQt5 UI render verification test."""

from __future__ import annotations

import os
import sys
import time
import unittest
from pathlib import Path

if sys.platform == "win32" and os.environ.get("LOCALQUOTA_RENDER_OUT"):
    # The offscreen backend can omit all Windows text while still drawing rings.
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ.setdefault("QT_SCALE_FACTOR", "2")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication

from localquota.models import Limit, Pair, WebAccount
from localquota.widget_view import LocalQuotaWindow


class UIRenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def test_refresh_animation_ends_while_sync_is_pending(self) -> None:
        win = LocalQuotaWindow()
        button = win._refresh_btn
        button.set_spinning(True)
        for _ in range(36):
            button._tick()
        button.set_spinning(True)
        self.assertFalse(button._timer.isActive())
        self.assertEqual(button._angle, 0)
        win.close()

    def test_render_four_columns_preview(self) -> None:
        now = time.time()
        win = LocalQuotaWindow()
        win.render_state(
            codex=Pair(
                short=Limit(82, now + 2 * 3600),
                week=Limit(61, now + 3 * 86400 + 21 * 3600),
                at=now,
            ),
            antigravity=Pair(
                short=Limit(45, now + 3600),
                week=Limit(18, now + 2 * 86400 + 12 * 3600),
                at=now,
            ),
            online=True,
            busy=False,
            bound=True,
            standalone=None,
            accounts=[
                WebAccount(
                    account="a" * 64,
                    label="学习",
                    slot=0,
                    enabled=True,
                    pair=Pair(
                        short=Limit(90, now + 3 * 3600 + 25 * 60),
                        week=Limit(75, now + 5 * 86400 + 20 * 3600),
                        at=now,
                        source="web",
                    ),
                ),
                WebAccount(
                    account="b" * 64,
                    label="工作",
                    slot=1,
                    enabled=True,
                    pair=Pair(
                        short=Limit(68, now + 1 * 3600 + 30 * 60),
                        week=Limit(53, now + 3 * 86400 + 5 * 3600),
                        at=now,
                        source="web",
                    ),
                ),
            ],
            interval=10,
            now=now,
            requested=False,
            notice="",
        )
        self.assertEqual(win.width(), 675)
        self.assertEqual(win.height(), 146)

        preview_out = os.environ.get("LOCALQUOTA_RENDER_OUT")
        if preview_out:
            out_path = Path(preview_out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            preview = win.grab()
            pixels = preview.toImage()
            for dial in win._panels[0]._short_dial, win._panels[-1]._week_dial:
                center = dial.mapTo(win, dial.rect().center())
                scale = preview.devicePixelRatio()
                x, y = round(center.x() * scale), round((center.y() - 17) * scale)
                radius = round(12 * scale)
                self.assertTrue(any(
                    pixels.pixelColor(i, j).lightness() > 200
                    for i in range(x - radius, x + radius)
                    for j in range(y - radius, y + radius)
                ), "Missing percentage text in preview")
            self.assertTrue(preview.save(str(out_path)))
            self.assertTrue(out_path.exists())
            self.assertGreater(out_path.stat().st_size, 2000)


if __name__ == "__main__":
    unittest.main()
