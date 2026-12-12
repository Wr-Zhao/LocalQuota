import io
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

import claude_status as cs


class ClaudeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.settings = self.root / "settings.json"
        self.cache = self.root / "claude.json"
        config = patch.dict(cs.os.environ, {"CLAUDE_CONFIG_DIR": str(self.root)})
        cache = patch.object(cs, "cache_path", return_value=self.cache)
        for mock in (config, cache):
            mock.start()
            self.addCleanup(mock.stop)

    def test_optional_config_preserves_other_fields(self):
        self.assertFalse(self.settings.exists())
        self.settings.write_text('{"theme":"dark"}')
        cs.configure(True)
        settings = json.loads(self.settings.read_bytes())
        self.assertEqual(settings["theme"], "dark")
        self.assertIn("claude_status.py", settings["statusLine"]["command"])
        cs.configure(True)
        self.cache.write_text("{}")
        cs.configure(False)
        self.assertEqual(json.loads(self.settings.read_bytes()), {"theme": "dark"})
        self.assertFalse(self.cache.exists())

    def test_installed_command_in_isolated_home(self):
        app_dir = self.root / "Apps 小组件" / "LocalQuota.app" / "Contents" / "Resources"
        app_dir.mkdir(parents=True)
        script = app_dir / "claude_status.py"
        shutil.copyfile(cs.__file__, script)
        env = dict(cs.os.environ, HOME=str(self.root), CLAUDE_CONFIG_DIR=str(self.root))
        command = ["/usr/bin/python3", "-I", "-B", str(script.resolve())]
        subprocess.run(command + ["--enable"], env=env, check=True, capture_output=True)
        configured = json.loads(self.settings.read_bytes())["statusLine"]["command"]
        self.assertEqual(shlex.split(configured), command)
        data = {"rate_limits": {"five_hour": {"used_percentage": 25, "resets_at": time.time() + 3600}}}
        out = subprocess.run(shlex.split(configured), env=env, check=True, capture_output=True,
                             input=json.dumps(data).encode())
        self.assertIn(b"5h 75%", out.stdout)
        cache = self.root / "Library/Application Support/LocalQuota/claude.json"
        self.assertEqual(json.loads(cache.read_bytes())["short"]["pct"], 75)
        subprocess.run(command + ["--disable"], env=env, check=True, capture_output=True)
        self.assertFalse(cache.exists())
        self.assertNotIn("statusLine", json.loads(self.settings.read_bytes()))

    def test_does_not_change_existing_command_or_invalid_config(self):
        for raw in [b'{"statusLine":{"command":"my command"}}', b'{"k":1,"k":3}', b'{', b'[]']:
            self.settings.write_bytes(raw)
            for enabled in [True, False]:
                with self.assertRaises(ValueError):
                    cs.configure(enabled)
                self.assertEqual(self.settings.read_bytes(), raw)

    def test_partial_missing_or_invalid(self):
        for bad in (None, [], {}, {"context_window":{"used_percentage":42}}):
            self.assertIsNone(cs.reading(bad, 100))
        for bad in (None, "2", True, -1, 101, float("nan")):
            self.assertIsNone(cs.reading({"rate_limits": {
                "five_hour": {"used_percentage": bad, "resets_at": 300}}}, 100))
        pair = cs.reading({"rate_limits": {"seven_day": {"used_percentage": 100, "resets_at": 500}}}, 100)
        self.assertEqual(pair["week"]["pct"], 0)
        self.assertNotIn("short", pair)

    def test_only_quota_record_is_persisted(self):
        payload = {"session_id":"sensitive", "workspace":{"cwd":"private"},
                   "rate_limits":{"five_hour":{"used_percentage":20.5, "resets_at":3600},
                                  "seven_day":{"used_percentage":0, "resets_at":7200}}}
        with patch.object(cs.sys, "stdin") as stdin, patch.object(cs.sys, "stdout", new_callable=io.StringIO) as out, \
                patch.object(cs.time, "time", return_value=100):
            stdin.buffer = io.BytesIO(json.dumps(payload).encode())
            cs.collect()
            self.assertIn("5h 80%", out.getvalue())
        self.assertEqual(json.loads(self.cache.read_bytes()), {
            "at":100, "source":"claude", "short":{"pct":79.5, "reset":3600},
            "week":{"pct":100, "reset":7200}})
