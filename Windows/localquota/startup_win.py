"""Windows startup registry toggle and local UI settings persistence."""

from __future__ import annotations

import contextlib
import json
import sys
from pathlib import Path
from typing import Any

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None  # type: ignore[assignment]

from localquota import bridge_win
from localquota.paths import APP_NAME, app_root, data_dir

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _launcher_command() -> str:
    py_exe = Path(sys.executable)
    pyw_exe = py_exe.with_name("pythonw.exe")
    runner = pyw_exe if pyw_exe.exists() else py_exe
    entry = app_root() / "run.pyw"
    return f'"{runner}" "{entry}"'


def is_login_enabled() -> bool:
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, APP_NAME)
            return bool(val)
    except OSError:
        return False


def set_login_enabled(enable: bool) -> None:
    if winreg is None:
        return
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
        if enable:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, _launcher_command())
        else:
            with contextlib.suppress(FileNotFoundError, OSError):
                winreg.DeleteValue(key, APP_NAME)


def settings_file() -> Path:
    return data_dir() / "settings.json"


def load_settings() -> dict[str, Any]:
    path = settings_file()
    defaults: dict[str, Any] = {
        "x": None,
        "y": None,
        "always_on_top": False,
        "show_tray": True,
    }
    if not path.exists():
        return defaults
    try:
        loaded = json.loads(path.read_bytes())
        if isinstance(loaded, dict):
            defaults.update(loaded)
    except Exception:
        pass
    return defaults


def save_settings(settings: dict[str, Any]) -> None:
    bridge_win.save(settings_file(), settings)
