"""Build a Windows ICO from the packaged KARA PNG logo."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "kara" / "presentation" / "resources" / "icons" / "KARA.png"
TARGET = Path(__file__).resolve().parent / "kara.ico"


def main() -> int:
    """Write packaging/kara.ico from the current brand PNG."""
    image = QImage(str(SOURCE))
    if image.isNull():
        raise SystemExit(f"Brand image is unavailable: {SOURCE}")
    square = image.scaled(
        256,
        256,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    if not square.save(str(TARGET), "ICO"):
        raise SystemExit(f"Could not write {TARGET}")
    print(TARGET)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
