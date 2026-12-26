"""Readable tray context menu styling that stays independent of the app theme."""

from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import QMenu, QStyleFactory

from kara.presentation.icons import action_icon, navigation_icon

_TRAY_MENU_STYLE = """
QMenu#TrayMenu {
    background-color: #FFFFFF;
    color: #1E293B;
    border: 1px solid #CBD5E1;
    padding: 6px;
}
QMenu#TrayMenu::item {
    color: #1E293B;
    background-color: transparent;
    padding: 7px 28px 7px 12px;
}
QMenu#TrayMenu::item:selected {
    background-color: #EFF6FF;
    color: #1E293B;
}
QMenu#TrayMenu::item:disabled {
    color: #64748B;
}
QMenu#TrayMenu::separator {
    height: 1px;
    background: #E2E8F0;
    margin: 4px 8px;
}
QMenu#TrayMenu::icon {
    padding-left: 8px;
}
"""

_ACTION_ICONS = {
    "نمایش کارا": ("view", "action"),
    "حالت کوچک": ("dashboard", "navigation"),
    "یادداشت سریع": ("notes", "navigation"),
    "ساعت شناور": ("clock", "action"),
    "خروج": ("logout", "action"),
}


def apply_tray_menu_style(menu: QMenu) -> None:
    """Keep tray menu text dark and attach a related icon to each action."""
    menu.setObjectName("TrayMenu")
    fusion = QStyleFactory.create("Fusion")
    if fusion is not None:
        menu.setStyle(fusion)
    palette = menu.palette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#1E293B"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#1E293B"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#1E293B"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#EFF6FF"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#1E293B"))
    menu.setPalette(palette)
    menu.setStyleSheet(_TRAY_MENU_STYLE)
    for action in menu.actions():
        mapping = _ACTION_ICONS.get(action.text())
        if mapping is None:
            continue
        name, kind = mapping
        pixmap = (
            navigation_icon(name, "#1E293B", 16)
            if kind == "navigation"
            else action_icon(name, "#1E293B", 16)
        )
        action.setIcon(QIcon(pixmap))
