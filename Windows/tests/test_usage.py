"""Unit tests for localquota.usage_win (Codex, Antigravity, HTTP/1.1 & h2c)."""

from __future__ import annotations

import datetime as dt
import http.server
import json
import socket
import struct
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from localquota import usage_win


class _LoopbackHTTP1Handler(http.server.BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        _ = self.rfile.read(length)
        token = self.headers.get("X-Codeium-Csrf-Token")
        body = json.dumps({"ok": True, "proto": "http1", "token": token}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:  # pragma: no cover
        return


def _start_h2c_mock_server(response_obj: dict) -> tuple[socket.socket, int, threading.Thread]:
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]

    def _serve() -> None:
        try:
            conn, _ = srv.accept()
            with conn:
                conn.settimeout(3.0)
                preface = b""
                while len(preface) < len(usage_win._H2_PREFACE):
                    preface += conn.recv(len(usage_win._H2_PREFACE) - len(preface))
                if preface != usage_win._H2_PREFACE:
                    return
                # Read SETTINGS + HEADERS + DATA
                seen_end_stream = False
                while not seen_end_stream:
                    hdr = usage_win._recv_exact(conn, 9)
                    length = (hdr[0] << 16) | (hdr[1] << 8) | hdr[2]
                    ftype = hdr[3]
                    flags = hdr[4]
                    payload = usage_win._recv_exact(conn, length) if length else b""
                    if ftype == 0x00 and (flags & 0x01):
                        seen_end_stream = True
                # Send server SETTINGS + HEADERS + DATA(END_STREAM)
                body = json.dumps(response_obj).encode("utf-8")
                conn.sendall(
                    usage_win._h2_frame(0x04, 0x00, 0, b"")
                    + usage_win._h2_frame(0x01, 0x04, 1, b"\x88")  # :status 200
                    + usage_win._h2_frame(0x00, 0x01, 1, body)
                )
                conn.shutdown(socket.SHUT_WR)
                while conn.recv(4096):
                    pass
        finally:
            srv.close()

    t = threading.Thread(target=_serve, daemon=True)
    t.start()
    return srv, port, t


class UsageTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name)
        p = patch.object(usage_win, "home", self.home)
        p.start()
        self.addCleanup(p.stop)

    def test_codex_partial_write_over_2mb(self) -> None:
        folder = self.home / ".codex" / "sessions" / "2026" / "12"
        folder.mkdir(parents=True)
        quota = dict(
            primary=dict(window_minutes=300, used_percent=7, resets_at=1900000000),
            secondary=dict(window_minutes=10080, used_percent=26, resets_at=1900500000),
        )
        event = dict(
            type="event_msg",
            timestamp=dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
            payload=dict(type="token_count", rate_limits=quota),
        )
        raw = json.dumps(event, separators=(",", ":"))
        (folder / "rollout-test.jsonl").write_text(
            "a" * 2100000 + "\n" + raw + "\n" + raw[:-8] + "\n" + raw[:-12],
            encoding="utf-8",
        )
        result = usage_win.codex()
        assert result is not None
        self.assertEqual(result["short"]["pct"], 93)
        self.assertEqual(result["week"]["pct"], 74)

    def test_antigravity_process_path_check(self) -> None:
        self.assertTrue(
            usage_win._is_antigravity_process(
                r"C:\Users\Example\AppData\Local\Programs\Antigravity\resources\bin\language_server_windows_x64.exe"
            )
        )
        self.assertTrue(usage_win._is_antigravity_process(r"C:\Users\Example\.gemini\antigravity\bin\agy.exe"))
        self.assertFalse(usage_win._is_antigravity_process(r"C:\Temp\language_server_windows_x64.exe"))
        self.assertFalse(usage_win._is_antigravity_process(r"C:\Windows\System32\notepad.exe"))

    def test_loopback_http1_fallback(self) -> None:
        server = http.server.HTTPServer(("127.0.0.1", 0), _LoopbackHTTP1Handler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            res = usage_win._post_loopback_json(port, "test-token-123")
            self.assertEqual(res["proto"], "http1")
            self.assertEqual(res["token"], "test-token-123")
        finally:
            server.shutdown()
            server.server_close()

    def test_loopback_h2c_direct(self) -> None:
        expected = {
            "response": {
                "groups": [
                    {
                        "buckets": [
                            {
                                "bucketId": "gemini-5h",
                                "remainingFraction": 0.45,
                                "resetTime": "2026-12-12T10:00:00Z",
                            },
                            {
                                "bucketId": "gemini-weekly",
                                "remainingFraction": 0.18,
                                "resetTime": "2026-12-15T10:00:00Z",
                            },
                        ]
                    }
                ]
            }
        }
        _srv, port, t = _start_h2c_mock_server(expected)
        try:
            res = usage_win._post_loopback_json(port, "h2-token")
            self.assertEqual(res, expected)
        finally:
            t.join(timeout=3.0)

    def test_antigravity_hub_and_gemini_mapping(self) -> None:
        folder = self.home / ".gemini" / "antigravity" / "daemon"
        folder.mkdir(parents=True)
        (folder / "hub_9123.json").write_text('{"pid":33,"csrfToken":"fixture"}', encoding="utf-8")
        with (
            patch.object(usage_win, "_verify_process_and_port") as verify,
            patch.object(usage_win, "_post_loopback_json") as post,
        ):
            verify.return_value = False
            self.assertEqual(usage_win.antigravity(), {})
            post.assert_not_called()

            verify.return_value = True
            post.return_value = {
                "response": {
                    "groups": [
                        {
                            "buckets": [
                                {"bucketId": "gemini-5h", "remainingFraction": 0.5, "resetTime": "2026-12-12T00:00:00Z"},
                                {"bucketId": "gemini-weekly", "remainingFraction": None, "resetTime": "2026-12-16T00:00:00Z"},
                            ]
                        }
                    ]
                }
            }
            gem = usage_win.gemini()
            assert gem is not None
            self.assertEqual(gem["short"]["pct"], 50.0)
            self.assertEqual(gem["week"]["pct"], 0)


if __name__ == "__main__":
    unittest.main()
