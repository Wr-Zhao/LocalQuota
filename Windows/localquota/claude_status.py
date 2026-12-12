"""Optional Claude Code statusLine adapter. Only persist the two quota windows."""
import json
import math
import os
from pathlib import Path
import shlex
import shutil
import sys
import tempfile
import time


def cache_path():
    if sys.platform == "win32":
        local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
        folder = Path(os.environ.get("LOCALQUOTA_DATA_DIR") or local / "LocalQuota")
    else:
        folder = Path.home() / "Library/Application Support/LocalQuota"
    return folder / "claude.json"


def reading(payload, now):
    limits = payload.get("rate_limits") if isinstance(payload, dict) else None
    if not isinstance(limits, dict):
        return None
    pair = {}
    for key, name in (("five_hour", "short"), ("seven_day", "week")):
        window = limits.get(key)
        if not isinstance(window, dict):
            continue
        used, reset = window.get("used_percentage"), window.get("resets_at")
        if (type(used) in (float, int) and 0 <= used <= 100
                and type(reset) in (float, int) and 0 < reset < 1e11):
            pair[name] = {"pct": 100 - used, "reset": reset}
    return dict(pair, at=now, source="claude") if pair else None


def write_json(path, data, previous=None):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
    try:
        tmp.write_bytes((json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode())
        if previous is not None:
            if path.is_symlink() or (path.read_bytes() if path.exists() else b"") != previous:
                raise ValueError("Claude Code 配置已变化，请重试。")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def status_line():
    script = Path(__file__).resolve().as_posix()
    if sys.platform == "win32":
        python = Path(sys.executable).with_name("python.exe").as_posix()
        # Claude Code uses Git Bash on Windows when available, PowerShell otherwise.
        bash = (os.environ.get("CLAUDE_CODE_GIT_BASH_PATH") or shutil.which("git")
                or (Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git/bin/bash.exe").exists())
        if not bash:
            return "& '{}' -I -B '{}'".format(python.replace("'", "''"), script.replace("'", "''"))
    else:
        python = "/usr/bin/python3"
    return shlex.join([python, "-I", "-B", script])


def unique_keys(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Claude Code 设置含重复键，已保留原文件。")
    return data


def configure(enable):
    """Invoked only on an explicit setup action, never during install or refresh."""
    folder = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    path = folder / "settings.json"
    if path.is_symlink():
        raise ValueError("设置文件为符号链接，已保留原文件。")
    raw = path.read_bytes() if path.exists() else b""
    try:
        settings = json.loads(raw, object_pairs_hook=unique_keys) if raw else {}
    except (json.JSONDecodeError, UnicodeError):
        raise ValueError("无法解析 Claude Code 设置，已保留原文件。") from None
    if not isinstance(settings, dict):
        raise ValueError("Claude Code 设置格式不符，已保留原文件。")
    expected = {"type": "command", "command": status_line()}
    if "statusLine" in settings and settings["statusLine"] != expected:
        raise ValueError("已有其他状态栏设置，未做修改。请先在 Claude Code 中处理原有 statusLine。")
    if enable:
        if "statusLine" not in settings:
            settings["statusLine"] = expected
            write_json(path, settings, previous=raw)
        return "已接入。请重启 Claude Code，收到回复后查看额度。"
    if "statusLine" in settings:
        del settings["statusLine"]
        write_json(path, settings, previous=raw)
    cache_path().unlink(missing_ok=True)
    return "已断开并清除 Claude 额度缓存。请重启 Claude Code。"


def collect():
    try:
        pair = reading(json.load(sys.stdin.buffer), time.time())
        if pair:
            write_json(cache_path(), pair)
            labels = []
            for name, title in (("short", "5h"), ("week", "7d")):
                if name in pair and pair[name]["reset"] > pair["at"]:
                    labels.append("{} {}%".format(title, math.floor(pair[name]["pct"] + 0.5)))
            if labels:
                print("Claude | remaining " + " | ".join(labels))
                return
    except (OSError, ValueError, RecursionError):
        pass
    print("Claude Code")


if __name__ == "__main__":
    if sys.argv[1:] in (["--enable"], ["--disable"]):
        try:
            print(configure(sys.argv[1] == "--enable"))
        except ValueError as error:
            print(str(error))
            sys.exit(1)
        except OSError:
            print("无法更新 Claude Code 设置，请检查文件权限。")
            sys.exit(1)
    elif len(sys.argv) == 1:
        collect()
