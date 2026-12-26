"""Apply theme-aware action icons to labeled toolbar and dialog buttons."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPalette
from PySide6.QtWidgets import QApplication, QPushButton

from kara.presentation.design_system import LIGHT_TOKENS
from kara.presentation.icons import action_icon


def current_action_colors() -> tuple[str, str, str]:
    """Return text, muted, and surface colors from the active application palette."""
    application = QApplication.instance()
    if not isinstance(application, QApplication):
        return LIGHT_TOKENS.text, LIGHT_TOKENS.muted, LIGHT_TOKENS.surface
    palette = application.palette()
    return (
        palette.color(QPalette.ColorRole.WindowText).name(),
        palette.color(QPalette.ColorRole.PlaceholderText).name(),
        palette.color(QPalette.ColorRole.Base).name(),
    )


def action_icon_color(
    button: QPushButton,
    *,
    text: str,
    muted: str,
    surface: str,
) -> str:
    """Pick an icon color that stays readable on primary, danger, and default buttons."""
    _ = muted
    if button.objectName() in {"PrimaryAction", "DangerAction", "AssistantSendButton"}:
        return surface
    return text


def apply_action_icon(
    button: QPushButton,
    icon_name: str,
    *,
    text: str | None = None,
    muted: str | None = None,
    surface: str | None = None,
    size: int = 16,
) -> None:
    """Attach a related action icon and keep the button label readable in RTL."""
    resolved_text, resolved_muted, resolved_surface = current_action_colors()
    color = action_icon_color(
        button,
        text=text or resolved_text,
        muted=muted or resolved_muted,
        surface=surface or resolved_surface,
    )
    button.setIcon(QIcon(action_icon(icon_name, color, size)))
    button.setIconSize(QSize(size, size))
    button.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
