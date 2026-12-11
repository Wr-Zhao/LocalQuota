"""Local Gemini account bindings, issue diagnostics, and manual snapshot parser."""

from __future__ import annotations

import datetime as dt
import json
import re
import time
from pathlib import Path
from typing import Any

from localquota import bridge_win
from localquota.models import Limit, Pair, WebAccount
from localquota.paths import data_dir

ISSUE_MESSAGES: dict[str, str] = {
    "no_window": "请打开普通窗口",
    "account": "请核对账号",
    "login": "请重新登录",
    "redirect": "请检查登录或网络",
    "timeout": "网页超时",
    "dom_miss": "未识别用量",
    "email_miss": "未识别账号",
    "format": "重置格式异常",
    "interrupted": "读取中断",
    "page": "网页未就绪",
}


def store_dir() -> Path:
    return data_dir()


def snapshot_file() -> Path:
    return store_dir() / "Gemini.json"


def binding_file() -> Path:
    return store_dir() / "binding.json"


def interval_file() -> Path:
    return store_dir() / "interval"


def is_bound() -> bool:
    return binding_file().exists()


def read_bindings() -> dict[str, Any] | None:
    path = binding_file()
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_bytes())
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def get_browser_name() -> str:
    b = read_bindings()
    if b and isinstance(b.get("browser"), str):
        return b["browser"]
    return "Chrome"


def get_interval() -> int:
    try:
        val = int(interval_file().read_text(encoding="utf-8").strip())
        return val if val in (0, 3, 5, 10, 15, 30) else 10
    except Exception:
        return 10


def set_interval(minutes: int) -> None:
    if minutes not in (0, 3, 5, 10, 15, 30):
        raise ValueError("Invalid interval")
    d = store_dir()
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / ".interval.tmp"
    tmp.write_text(str(minutes), encoding="utf-8")
    tmp.replace(interval_file())


def is_connected() -> bool:
    return bridge_win.is_watch_connected(store_dir())


def load_accounts() -> list[WebAccount]:
    d = store_dir()
    bindings = read_bindings()
    if not bindings or not isinstance(bindings.get("accounts"), list):
        return []
    live = is_connected()
    now = time.time()
    result: list[WebAccount] = []
    for raw in bindings["accounts"]:
        if not isinstance(raw, dict):
            continue
        key = str(raw.get("account", ""))
        label = str(raw.get("label", ""))
        slot = raw.get("slot")
        enabled = bool(raw.get("enabled", False))
        if not isinstance(slot, int):
            continue
        item = WebAccount(account=key, label=label, slot=slot, enabled=enabled)
        if enabled and re.fullmatch(r"[a-f0-9]{64}", key):
            problem_path = d / f"usage-{key}.issue"
            if not live:
                item.issue = "扩展未连接"
            elif problem_path.exists():
                try:
                    code = json.loads(problem_path.read_bytes())
                    if isinstance(code, str) and code in ISSUE_MESSAGES:
                        item.issue = ISSUE_MESSAGES[code]
                        item.issue_at = problem_path.stat().st_mtime
                except Exception:
                    pass
            usage_path = d / f"usage-{key}.json"
            if usage_path.exists():
                try:
                    pair = Pair.from_dict(json.loads(usage_path.read_bytes()))
                    if pair and pair.at > now - 604800:
                        item.pair = pair
                except Exception:
                    pass
        result.append(item)
    return result


def load_snapshot() -> Pair | None:
    path = snapshot_file()
    if not path.exists():
        return None
    try:
        pair = Pair.from_dict(json.loads(path.read_bytes()))
        if pair and pair.at > time.time() - 7 * 86400:
            return pair
    except Exception:
        pass
    return None


def save_snapshot(pair: Pair) -> None:
    bridge_win.save(snapshot_file(), pair.to_dict())


def clear_snapshot() -> None:
    snapshot_file().unlink(missing_ok=True)


def parse_snapshot_text(text: str, now: dt.datetime | None = None) -> Pair | None:
    """Parse pasted Chinese Gemini usage text into a Pair."""
    now = now or dt.datetime.now()
    clean = re.sub(r"\s+", "", text).replace("：", ":").replace("％", "%")
    a = clean.find("当前用量")
    b = clean.find("每周限额")
    if a < 0 or b < 0 or a + 4 > b:
        return None

    def _read_part(segment: str, weekly: bool) -> Limit | None:
        m_used = re.search(r"已使用([0-9]{1,3})%", segment)
        if not m_used:
            return None
        used = int(m_used.group(1))
        if not 0 <= used <= 100:
            return None
        m_mdhm = re.search(r"重置时间:([0-9]{1,2})月([0-9]{1,2})日([0-9]{1,2}):([0-9]{2})", segment)
        m_hm = re.search(r"重置时间:([0-9]{1,2}):([0-9]{2})", segment)
        try:
            if m_mdhm:
                month, day, hour, minute = (int(m_mdhm.group(i)) for i in range(1, 5))
                year_bump = int((month, day) < (now.month, now.day) and now.month == 12 and month == 1)
                reset_dt = dt.datetime(now.year + year_bump, month, day, hour, minute, 0)
            elif m_hm:
                hour, minute = int(m_hm.group(1)), int(m_hm.group(2))
                reset_dt = dt.datetime(now.year, now.month, now.day, hour, minute, 0)
                if reset_dt < now - dt.timedelta(seconds=120):
                    reset_dt += dt.timedelta(days=1)
            else:
                return None
        except ValueError:
            return None
        delta = (reset_dt - now).total_seconds()
        max_window = 8 * 86400 if weekly else 12 * 3600
        if not -120 <= delta < max_window:
            return None
        if reset_dt < now:
            reset_dt = now
        return Limit(pct=float(100 - used), reset=reset_dt.timestamp())

    short = _read_part(clean[a + 4 : b], False)
    week = _read_part(clean[b + 4 :], True)
    if not short or not week:
        return None
    return Pair(short=short, week=week, at=now.timestamp(), source=None)
