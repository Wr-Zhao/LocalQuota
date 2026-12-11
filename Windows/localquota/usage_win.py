"""Windows quota collector for Codex and Antigravity (Gemini)."""

from __future__ import annotations

import datetime
import http.client
import json
import os
import re
import socket
import struct
import time
from pathlib import Path
from typing import Any

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None  # type: ignore[assignment]

home = Path.home()

_H2_PREFACE = b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"
_QUOTA_PATH = "/exa.language_server_pb.LanguageServerService/RetrieveUserQuotaSummary"
_QUOTA_BODY = json.dumps(
    {
        "metadata": {
            "ideName": "antigravity",
            "extensionName": "antigravity",
            "locale": "en",
            "ideVersion": "unknown",
        }
    }
).encode("utf-8")


def _encode_hpack_int(value: int, prefix_bits: int, first_byte_mask: int = 0) -> bytes:
    max_prefix = (1 << prefix_bits) - 1
    if value < max_prefix:
        return bytes([first_byte_mask | value])
    out = bytearray([first_byte_mask | max_prefix])
    value -= max_prefix
    while value >= 128:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _encode_hpack_literal(name: str, value: str) -> bytes:
    nb = name.lower().encode("ascii")
    vb = value.encode("ascii")
    return (
        b"\x00"
        + _encode_hpack_int(len(nb), 7, 0)
        + nb
        + _encode_hpack_int(len(vb), 7, 0)
        + vb
    )


def _h2_frame(frame_type: int, flags: int, stream_id: int, payload: bytes) -> bytes:
    length = len(payload)
    header = struct.pack("!I", (length << 8) | frame_type) + struct.pack(
        "!BI", flags, stream_id & 0x7FFFFFFF
    )
    return header + payload


def _recv_exact(sock: socket.socket, count: int) -> bytes:
    buf = bytearray()
    while len(buf) < count:
        chunk = sock.recv(count - len(buf))
        if not chunk:
            raise ConnectionError("Unexpected EOF on loopback socket")
        buf.extend(chunk)
    return bytes(buf)


def _post_h2c(port: int, path: str, headers: dict[str, str], body: bytes, timeout: float = 6.0) -> dict[str, Any]:
    """Minimal RFC 7540 HTTP/2 prior-knowledge (h2c) POST over 127.0.0.1."""
    hpack_entries = [
        (":method", "POST"),
        (":scheme", "http"),
        (":authority", f"127.0.0.1:{port}"),
        (":path", path),
        ("content-length", str(len(body))),
    ]
    for k, v in headers.items():
        hpack_entries.append((k.lower(), v))
    header_block = b"".join(_encode_hpack_literal(k, v) for k, v in hpack_entries)

    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall(
            _H2_PREFACE
            + _h2_frame(0x04, 0x00, 0, b"")  # SETTINGS
            + _h2_frame(0x01, 0x04, 1, header_block)  # HEADERS (END_HEADERS)
            + _h2_frame(0x00, 0x01, 1, body)  # DATA (END_STREAM)
        )

        chunks: list[bytes] = []
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            remaining = max(0.2, deadline - time.monotonic())
            sock.settimeout(remaining)
            raw_hdr = _recv_exact(sock, 9)
            # Detect HTTP/1.x response early so caller can fall back cleanly.
            if raw_hdr.startswith(b"HTTP/1."):
                raise ValueError("Server responded with HTTP/1.x")
            length = (raw_hdr[0] << 16) | (raw_hdr[1] << 8) | raw_hdr[2]
            frame_type = raw_hdr[3]
            flags = raw_hdr[4]
            stream_id = struct.unpack("!I", raw_hdr[5:9])[0] & 0x7FFFFFFF
            if length > 4 * 1024 * 1024:
                raise ValueError("Oversized HTTP/2 frame")
            payload = _recv_exact(sock, length) if length else b""

            if frame_type == 0x04 and not (flags & 0x01):  # SETTINGS -> ACK
                try:
                    sock.sendall(_h2_frame(0x04, 0x01, 0, b""))
                except OSError:
                    pass
            elif frame_type == 0x06 and not (flags & 0x01):  # PING -> ACK
                try:
                    sock.sendall(_h2_frame(0x06, 0x01, 0, payload[:8]))
                except OSError:
                    pass
            elif frame_type == 0x00 and stream_id == 1:  # DATA
                data = payload
                if flags & 0x08 and data:  # PADDED
                    pad_len = data[0]
                    data = data[1 : len(data) - pad_len] if pad_len < len(data) else b""
                if data:
                    chunks.append(data)
                if flags & 0x01:  # END_STREAM
                    break
                if length > 0:
                    inc = struct.pack("!I", length)
                    try:
                        sock.sendall(_h2_frame(0x08, 0x00, 0, inc) + _h2_frame(0x08, 0x00, 1, inc))
                    except OSError:
                        pass
            elif frame_type == 0x01 and stream_id == 1 and (flags & 0x01):  # HEADERS + END_STREAM
                break
            elif frame_type in (0x03, 0x07):  # RST_STREAM or GOAWAY
                break

        raw = b"".join(chunks)
        if not raw:
            raise ValueError("Empty HTTP/2 response")
        parsed = json.loads(raw.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("Expected JSON object")
        return parsed


def _post_http1(port: int, path: str, headers: dict[str, str], body: bytes, timeout: float = 6.0) -> dict[str, Any]:
    """Direct 127.0.0.1 HTTP/1.1 POST without system proxy."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request("POST", path, body=body, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        if resp.status != 200:
            raise ValueError(f"HTTP {resp.status}")
        parsed = json.loads(raw.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("Expected JSON object")
        return parsed
    finally:
        conn.close()


def _post_loopback_json(port: int, token: str, timeout: float = 6.0) -> dict[str, Any]:
    headers = {
        "Content-Type": "application/json",
        "Connect-Protocol-Version": "1",
        "X-Codeium-Csrf-Token": token,
    }
    try:
        return _post_h2c(port, _QUOTA_PATH, headers, _QUOTA_BODY, timeout=timeout)
    except Exception:
        return _post_http1(port, _QUOTA_PATH, headers, _QUOTA_BODY, timeout=timeout)


def _is_antigravity_process(exe_path: str) -> bool:
    if not exe_path:
        return False
    p = Path(exe_path)
    name = p.name.lower()
    if name in ("agy", "agy.exe"):
        return True
    if re.fullmatch(r"language_server(?:_[a-z0-9_-]+)?(?:\.exe)?", name):
        norm = str(p).replace("\\", "/").lower()
        return "/antigravity/" in norm or "/antigravity.app/" in norm
    return False


def _verify_process_and_port(pid: int, port: int) -> bool:
    if psutil is None:
        return False
    try:
        proc = psutil.Process(pid)
        exe_path = proc.exe()
        if not _is_antigravity_process(exe_path):
            return False
        connections = getattr(proc, "net_connections", None) or proc.connections
        for conn in connections(kind="tcp"):
            if (
                conn.status == psutil.CONN_LISTEN
                and conn.laddr
                and conn.laddr.ip == "127.0.0.1"
                and conn.laddr.port == port
            ):
                return True
    except (psutil.Error, OSError):
        return False
    return False


def antigravity() -> dict[str, Any]:
    root = home / ".gemini" / "antigravity" / "daemon"
    if not root.exists():
        return {}
    candidates: list[tuple[float, Path]] = []
    for path in root.glob("hub_*.json"):
        try:
            candidates.append((path.stat().st_mtime, path))
        except OSError:
            continue
    files = [p for _, p in sorted(candidates, reverse=True)]
    for path in files[:4]:
        try:
            if path.is_symlink():
                continue
            data = json.loads(path.read_bytes())
            port = int(path.stem.split("_")[1])
            pid = int(data["pid"])
            token = data["csrfToken"]
            if not 0 < port < 65536 or pid <= 1 or not re.fullmatch(r"[a-zA-Z0-9._=-]{1,256}", token):
                continue
            if not _verify_process_and_port(pid, port):
                continue
            return _post_loopback_json(port, token)
        except Exception:
            continue
    return {}


def epoch(t: str) -> float:
    return datetime.datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp()


def gemini() -> dict[str, Any] | None:
    raw = antigravity()
    results: dict[str, Any] = {}
    for group in raw.get("response", {}).get("groups", []):
        for bucket in group.get("buckets", []):
            k = {"gemini-5h": "short", "gemini-weekly": "week"}.get(bucket.get("bucketId"))
            if not k:
                continue
            reset = epoch(bucket["resetTime"]) if bucket.get("resetTime") else None
            frac = bucket.get("remainingFraction")
            if frac is None and reset:
                frac = 0
            if isinstance(frac, (int, float)) and 0 <= frac <= 1:
                results[k] = {"pct": 100 * frac, "reset": reset}
    if results:
        return dict(results, at=time.time())
    return None


def codex() -> dict[str, Any] | None:
    root = home / ".codex" / "sessions"
    if not root.exists():
        return None
    files: list[tuple[float, Path]] = []
    # Resumed sessions can be in older date folders.
    for base, _dirs, names in os.walk(root):
        for n in names:
            if not n.startswith("rollout-") or not n.endswith(".jsonl"):
                continue
            p = Path(base) / n
            try:
                if not p.is_symlink():
                    files.append((p.stat().st_mtime, p))
            except OSError:
                pass
    latest: dict[str, Any] | None = None
    for mtime, p in sorted(files, reverse=True)[:16]:
        if latest and mtime < latest["at"] - 2:
            break
        if mtime < time.time() - 8 * 86400:
            break
        try:
            with p.open("rb") as fh:
                fh.seek(max(0, fh.seek(0, 2) - 2097152))
                lines = fh.read().splitlines()
            for line in reversed(lines):
                if b'"type":"token_count"' not in line[:200] or b'"rate_limits"' not in line:
                    continue
                try:
                    event = json.loads(line)
                    if event.get("type") != "event_msg" or event["payload"].get("type") != "token_count":
                        continue
                    rl = event["payload"].get("rate_limits") or {}
                    if rl.get("limit_id") not in ("codex", None):
                        continue
                    at = epoch(event["timestamp"])
                    if latest and at <= latest["at"]:
                        break
                    result: dict[str, Any] = {}
                    for slot in ("primary", "secondary"):
                        w = rl.get(slot) or {}
                        k = {300: "short", 10080: "week"}.get(w.get("window_minutes"))
                        used = w.get("used_percent")
                        resets_at = w.get("resets_at")
                        if (
                            k
                            and isinstance(used, (int, float))
                            and 0 <= used <= 100
                            and (resets_at is None or (isinstance(resets_at, (int, float)) and 0 < resets_at < 1e11))
                        ):
                            result[k] = {"pct": 100 - used, "reset": resets_at}
                    if result:
                        latest = dict(result, at=at)
                        break
                except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
                    continue
        except (ValueError, OSError, KeyError, TypeError):
            continue
    return latest


def collect_all() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, fn in [("codex", codex), ("gemini", gemini)]:
        try:
            out[name] = fn()
        except Exception:
            out[name] = None
    return out


if __name__ == "__main__":
    print(json.dumps(collect_all(), allow_nan=False))
