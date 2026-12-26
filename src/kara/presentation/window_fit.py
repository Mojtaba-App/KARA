"""Keep dialogs fully inside the usable screen area above the taskbar."""

from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget


def available_screen_rect(widget: QWidget) -> QRect:
    """Return the screen area that excludes the taskbar and system docks."""
    screen = widget.screen()
    if screen is None:
        parent = widget.parentWidget()
        if parent is not None:
            screen = parent.screen()
    if screen is None:
        application = QGuiApplication.instance()
        if isinstance(application, QGuiApplication):
            screen = application.primaryScreen()
    if screen is None:
        return QRect(0, 0, 1280, 720)
    return screen.availableGeometry()


def fit_dialog_to_available_screen(
    dialog: QWidget,
    *,
    preferred_width: int | None = None,
    preferred_height: int | None = None,
    margin: int = 16,
) -> None:
    """Resize and raise a dialog so its actions stay visible above the taskbar."""
    available = available_screen_rect(dialog)
    max_width = max(320, available.width() - margin * 2)
    max_height = max(280, available.height() - margin * 2)
    width = min(preferred_width or max(dialog.width(), dialog.minimumWidth()), max_width)
    height = min(preferred_height or max(dialog.height(), dialog.minimumHeight()), max_height)
    width = min(max(width, min(dialog.minimumWidth(), max_width)), max_width)
    height = min(max(height, min(dialog.minimumHeight(), max_height)), max_height)
    dialog.setMaximumSize(max_width, max_height)
    dialog.resize(width, height)

    parent = dialog.parentWidget()
    if parent is not None and parent.isVisible():
        center = parent.mapToGlobal(parent.rect().center())
    else:
        center = available.center()
    x = center.x() - width // 2
    y = center.y() - height // 2
    max_x = available.right() - width - margin + 1
    max_y = available.bottom() - height - margin + 1
    x = min(max(x, available.left() + margin), max(available.left() + margin, max_x))
    y = min(max(y, available.top() + margin), max(available.top() + margin, max_y))
    dialog.move(x, y)
    dialog.raise_()
    dialog.activateWindow()
