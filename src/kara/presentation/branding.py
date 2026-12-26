"""Application logo loading for the window, tray, sidebar brand, and assistant launcher."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QIcon, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

_ICON_DIR = Path(__file__).resolve().parent / "resources" / "icons"
_ICON_CANDIDATES = (_ICON_DIR / "KARA.png", _ICON_DIR / "KARA.webp")
_ASSISTANT_ICON_PATH = _ICON_DIR / "KARA_ai.png"
_ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)


def app_icon_path() -> Path:
    """Return the packaged KARA logo path, preferring the processed PNG."""
    for candidate in _ICON_CANDIDATES:
        if candidate.is_file():
            return candidate
    return _ICON_CANDIDATES[0]


def assistant_icon_path() -> Path:
    """Return the packaged assistant mascot path."""
    return _ASSISTANT_ICON_PATH


def device_pixel_ratio() -> float:
    """Return the primary screen scale, or 1.0 before a GUI application exists."""
    application = QGuiApplication.instance()
    if not isinstance(application, QGuiApplication):
        return 1.0
    screen = application.primaryScreen()
    if screen is None:
        return 1.0
    return max(1.0, float(screen.devicePixelRatio()))


def _scaled_pixmap(path: Path, size: int) -> QPixmap:
    source = QPixmap(str(path))
    if source.isNull():
        return QPixmap()
    ratio = device_pixel_ratio()
    scaled = source.scaled(
        max(1, int(size * ratio)),
        max(1, int(size * ratio)),
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    scaled.setDevicePixelRatio(ratio)
    return scaled


def load_app_icon() -> QIcon:
    """Load the KARA logo as a multi-size window and tray icon."""
    source = QPixmap(str(app_icon_path()))
    icon = QIcon()
    if source.isNull():
        return icon
    for size in _ICON_SIZES:
        icon.addPixmap(
            source.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
    return icon


def load_brand_pixmap(size: int = 36) -> QPixmap:
    """Return a square brand pixmap for the sidebar mark."""
    return _scaled_pixmap(app_icon_path(), size)


def load_assistant_pixmap(size: int = 84) -> QPixmap:
    """Return the assistant mascot pixmap for the sidebar launcher."""
    return _scaled_pixmap(_ASSISTANT_ICON_PATH, size)


def apply_application_icon(application: QApplication) -> QIcon:
    """Set the process-wide window icon from the packaged logo."""
    icon = load_app_icon()
    if not icon.isNull():
        application.setWindowIcon(icon)
    return icon


def apply_widget_icon(widget: QWidget) -> None:
    """Apply the packaged logo to one top-level widget."""
    icon = load_app_icon()
    if not icon.isNull():
        widget.setWindowIcon(icon)
