"""Unit tests for localquota.bridge_win (Windows Native Messaging host)."""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from localquota import bridge_win as b
from localquota.paths import app_root


class BridgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name) / "data"
        self.registry: dict[str, str] = {}

        p_base = patch.object(b, "BASE", self.base)
        p_reg = patch.object(
            b,
            "register_registry",
            side_effect=lambda name, mp: self.registry.__setitem__(b.BROWSER_REG_PATHS[name], str(mp)),
        )
        p_unreg = patch.object(
            b,
            "unregister_registry",
            side_effect=lambda name: self.registry.pop(b.BROWSER_REG_PATHS[name], None),
        )
        project = patch.object(b, "app_root", return_value=self.base.parent)
        for p in (p_base, p_reg, p_unreg, project):
            p.start()
            self.addCleanup(p.stop)

        b.bind("one@example.org", 0, "One")
        b.bind("two@example.org", 1, "Two")
        self.keys = [r["account"] for r in b.accounts()]

    def msg(self, i: int) -> dict:
        now = dt.datetime.now()
        return dict(
            op="save",
            slot=i,
            account=self.keys[i],
            short=dict(used=12 + i, reset=(now + dt.timedelta(hours=2)).strftime("%H:%M")),
            week=dict(used=35 + i, reset=(now + dt.timedelta(days=2)).strftime("%m月%d日%H:%M")),
        )

    def test_extension_origin_and_no_raw_email_saved(self) -> None:
        manifest = json.loads((app_root() / "extension" / "manifest.json").read_text(encoding="utf-8"))
        key = hashlib.sha256(base64.b64decode(manifest["key"])).hexdigest()[:32]
        expected_origin = (
            "chrome-extension://"
            + key.translate(str.maketrans("0123456789abcdef", "abcdefghijklmnop"))
            + "/"
        )
        self.assertEqual(expected_origin, b.ORIGIN)
        self.assertNotIn("@", (b.BASE / b.CONFIG).read_text(encoding="utf-8"))

    def test_private_binding_and_removal(self) -> None:
        with self.assertRaises(ValueError):
            b.bind("one@example.org", 0, "one@example.org")
        request = self.base / "refresh.request"
        b.save(request, {"id": "a" * 36, "account": self.keys[0]})
        b.change("--remove", self.keys[0])
        self.assertFalse(request.exists())
        self.assertEqual(b.accounts()[0]["account"], self.keys[1])

    def test_match_and_mismatch_protection(self) -> None:
        for i in (0, 1):
            self.assertEqual(b.handle(self.msg(i))["status"], "ok")
            self.assertEqual(json.loads(b.cache(self.keys[i]).read_text(encoding="utf-8"))["week"]["pct"], 65 - i)
        m = self.msg(0)
        m["account"] = self.keys[1]
        self.assertEqual(b.handle(m)["status"], "account")
        self.assertEqual(json.loads(b.cache(self.keys[1]).read_text(encoding="utf-8"))["week"]["pct"], 64)

    def test_validation_errors(self) -> None:
        with self.assertRaises(ValueError):
            b.bind("other@example.org", 0, "Other")
        with self.assertRaises(ValueError):
            b.bind("one@example.org", 0, "One", "../../evil")
        m = self.msg(1)
        m["week"]["used"] = 102
        with self.assertRaises(ValueError):
            b.handle(m)
        self.assertFalse(b.cache(self.keys[1]).exists())

    def test_toggle_and_remove(self) -> None:
        b.change("--toggle", self.keys[1])
        self.assertEqual(b.handle({"op": "config"})["slots"], [0])
        self.assertEqual(b.handle(self.msg(1))["status"], "account")
        b.change("--toggle", self.keys[1])
        self.assertEqual(b.handle(self.msg(1))["status"], "ok")
        b.change("--remove", self.keys[1])
        self.assertFalse(b.cache(self.keys[1]).exists())
        self.assertEqual(len(b.accounts()), 1)

    def test_clock_wrap(self) -> None:
        now = dt.datetime(2026, 12, 31, 22, 0, 0)

        def _delta(t: str, weekly: bool = False) -> float:
            return b.limit(dict(used=12, reset=t), weekly, now)["reset"] - now.timestamp()

        self.assertEqual(_delta("21:59"), 0)
        self.assertEqual(_delta("21:57", True), 86400 - 180)
        self.assertEqual(_delta("06:00"), 28800)
        self.assertEqual(_delta("1月1日06:00", True), 28800)
        with self.assertRaises(ValueError):
            _delta("14:00")
        with self.assertRaises(ValueError):
            _delta("13月31日06:00", True)

    def test_reorder(self) -> None:
        before = b.accounts()
        slots = [dict(slot=1 - i, account=self.keys[i]) for i in (0, 1)]
        for bad in (slots[:1], [slots[0], slots[0]], [slots[0], dict(slot=0, account="f" * 64)]):
            self.assertEqual(b.handle(dict(op="reorder", slots=bad))["status"], "account")
            self.assertEqual(b.accounts(), before)
        self.assertEqual(b.handle(dict(op="reorder", slots=slots))["status"], "ok")
        self.assertEqual([x["slot"] for x in b.accounts()], [1, 0])

    def test_issue_and_browser_switch(self) -> None:
        b.handle(dict(op="issue", slot=0, code="timeout"))
        self.assertTrue(b.issue(self.keys[0]).exists())
        b.handle(self.msg(0))
        self.assertFalse(b.issue(self.keys[0]).exists())

        b.bind("one@example.org", 0, "One", "Edge")
        self.assertIn(b.BROWSER_REG_PATHS["Edge"], self.registry)
        self.assertNotIn(b.BROWSER_REG_PATHS["Chrome"], self.registry)
        self.assertTrue(b.host_manifest_path("Edge").exists())
        self.assertFalse(b.host_manifest_path("Chrome").exists())

        (b.BASE / "interval").write_text("0", encoding="utf-8")
        self.assertEqual(b.handle(dict(op="config"))["interval"], 0)

    def test_native_protocol_with_windows_parent_window_arg(self) -> None:
        env = dict(os.environ, LOCALQUOTA_DATA_DIR=str(self.base))
        raw = b'{"op":"config"}'
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(b.__file__).resolve()), b.ORIGIN, "--parent-window=12345"],
            input=struct.pack("=I", len(raw)) + raw,
            capture_output=True,
            env=env,
            timeout=10,
            check=True,
        )
        size = struct.unpack("=I", proc.stdout[:4])[0]
        self.assertEqual(size, len(proc.stdout) - 4)
        self.assertEqual(json.loads(proc.stdout[4:]), {"slots": [0, 1], "interval": 10})

    def test_watch_connection_and_refresh_ack(self) -> None:
        env = dict(os.environ, LOCALQUOTA_DATA_DIR=str(self.base))
        proc = subprocess.Popen(
            [sys.executable, "-I", "-B", str(Path(b.__file__).resolve()), b.ORIGIN],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        assert proc.stdin is not None and proc.stdout is not None
        try:
            raw = b'{"op":"watch"}'
            proc.stdin.write(struct.pack("=I", len(raw)) + raw)
            proc.stdin.flush()

            def _read_msg() -> dict:
                hdr = proc.stdout.read(4)
                self.assertEqual(len(hdr), 4)
                sz = struct.unpack("=I", hdr)[0]
                return json.loads(proc.stdout.read(sz).decode("utf-8"))

            self.assertEqual(_read_msg(), {"ready": True})
            self.assertTrue(b.is_watch_connected(self.base))

            # Trigger refresh.request
            (self.base / "refresh.request").write_text(json.dumps({"id": "a" * 36}), encoding="utf-8")
            self.assertEqual(_read_msg(), {"refresh": "a" * 36})
            self.assertEqual(b.handle({"op":"claim","id":"a" * 36})["status"], "ok")

            # Trigger interval config change
            (self.base / "interval").write_text("15", encoding="utf-8")
            self.assertEqual(_read_msg(), {"configure": True})

            # Closing stdin cleanly terminates watch and releases watch.lock
            proc.stdin.close()
            proc.wait(timeout=5)
            time.sleep(0.1)
            self.assertFalse(b.is_watch_connected(self.base))
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=3)
            for pipe in (proc.stdin, proc.stdout, proc.stderr):
                if pipe and not pipe.closed:
                    pipe.close()


if __name__ == "__main__":
    unittest.main()
