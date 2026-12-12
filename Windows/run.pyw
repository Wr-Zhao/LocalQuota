"""Windowless GUI entry point for LocalQuota on Windows."""

from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from localquota.app import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
