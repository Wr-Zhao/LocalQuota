"""Offscreen PyQt5 UI render verification test."""

from __future__ import annotations

import os
import sys
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication

from localquota.models import Limit, Pair, WebAccount
from localquota.widget_view import LocalQuotaWindow


class UIRenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(sys.argv)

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
            win.grab().save(str(out_path))
            self.assertTrue(out_path.exists())
            self.assertGreater(out_path.stat().st_size, 2000)


if __name__ == "__main__":
    unittest.main()
