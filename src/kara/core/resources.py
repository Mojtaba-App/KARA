"""Locate bundled files in the source tree and in a frozen Windows build."""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    """Return whether this process is running from a frozen executable."""
    return bool(getattr(sys, "frozen", False))


def bundle_root() -> Path:
    """Return the folder that contains Alembic files and other shipped assets."""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if isinstance(meipass, str) and meipass:
            return Path(meipass)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[3]
