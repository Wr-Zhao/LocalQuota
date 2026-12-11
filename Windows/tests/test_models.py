"""Unit tests for localquota.models and localquota.gemini_store."""

from __future__ import annotations

import datetime as dt
import unittest

from localquota import gemini_store
from localquota.models import Limit, Pair


class ModelsTests(unittest.TestCase):
    def test_limit_percentage_and_countdown(self) -> None:
        now = 1_700_000_000.0
        self.assertEqual(Limit(0.4, now + 120).percentage, "<1%")
        self.assertEqual(Limit(99.4, now + 120).percentage, ">99%")
        self.assertEqual(Limit(50.5, now + 120).percentage, "51%")
        self.assertEqual(Limit(82.0, now + 7200).detail(now), "2时0分后")
        self.assertEqual(Limit(61.0, now + 3 * 86400 + 21 * 3600).detail(now), "3天21时后")
        self.assertEqual(Limit(10.0, now + 5 * 60).detail(now), "5分后")
        self.assertEqual(Limit(10.0, now - 10).detail(now), "待更新")
        self.assertEqual(Limit(10.0, now - 10).summary(now), "待更新")
        self.assertEqual(Limit(10.0, None).detail(now), "暂无时间")

    def test_pair_delayed(self) -> None:
        now = 1_700_000_000.0
        p = Pair(short=Limit(80, now + 3600), week=Limit(60, now + 86400), at=now - 1000, source="web")
        self.assertTrue(p.delayed(now, 10))
        self.assertFalse(p.delayed(now, 0))
        self.assertFalse(p.delayed(now, 15))

    def test_parse_snapshot_text(self) -> None:
        now = dt.datetime(2026, 12, 11, 20, 0, 0)
        text = "当前用量 已使用 18% 重置时间：22:30\n每周限额 已使用 35％ 重置时间：12月15日08:00"
        pair = gemini_store.parse_snapshot_text(text, now=now)
        assert pair is not None and pair.short is not None and pair.week is not None
        self.assertEqual(pair.short.pct, 82.0)
        self.assertEqual(pair.week.pct, 65.0)
        self.assertIsNone(gemini_store.parse_snapshot_text("无效文本", now=now))


if __name__ == "__main__":
    unittest.main()
