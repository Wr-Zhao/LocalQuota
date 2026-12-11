"""Cross-module paths and directories for LocalQuota on Windows."""

from __future__ import annotations

import os
from pathlib import Path


APP_NAME = "LocalQuota"
HOST_NAME = "local.win.localquota"
EXTENSION_ORIGIN = "chrome-extension://alhldpacdmfagjkkcofabfaimmpodagc/"


def app_root() -> Path:
    """Return the root directory of the LocalQuota-Windows installation."""
    return Path(__file__).resolve().parent.parent


def extension_dir() -> Path:
    """Return the path to the unpacked Chromium extension directory."""
    return app_root() / "extension"


def data_dir() -> Path:
    """Return the per-user local data directory (%LOCALAPPDATA%\\LocalQuota)."""
    override = os.environ.get("LOCALQUOTA_DATA_DIR")
    if override:
        return Path(override)
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / APP_NAME
    return Path.home() / "AppData" / "Local" / APP_NAME
