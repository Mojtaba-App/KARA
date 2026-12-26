"""System-tray lifecycle adapter with explicit capability reporting."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget


@dataclass(frozen=True, slots=True)
class TrayCapability:
    """Whether the current session can host a persistent tray icon."""

    supported: bool
    reason: str | None = None


class TrayAdapter:
    """Own one tray icon and route menu actions to the presentation shell."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        icon: QIcon | None = None,
    ) -> None:
        self._parent = parent
        self._icon = icon or QIcon()
        self._tray: QSystemTrayIcon | None = None
        self._menu: QMenu | None = None

    def capability(self) -> TrayCapability:
        """Report whether Qt can keep a tray icon visible."""
        if QApplication.instance() is None:
            return TrayCapability(False, "A Qt application instance is required for the tray.")
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return TrayCapability(False, "The current platform does not expose a system tray.")
        return TrayCapability(True)

    def start(
        self,
        *,
        on_show: Callable[[], None],
        on_mini_mode: Callable[[], None],
        on_quick_note: Callable[[], None],
        on_floating_clock: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> bool:
        """Create the tray icon and menu when the platform supports it."""
        if self._tray is not None:
            return True
        if not self.capability().supported:
            return False
        tray = QSystemTrayIcon(self._parent)
        application = QApplication.instance()
        icon = self._icon
        if icon.isNull() and isinstance(application, QApplication):
            icon = application.windowIcon()
        if icon.isNull() and isinstance(application, QApplication):
            style = application.style()
            icon = style.standardIcon(style.StandardPixmap.SP_ComputerIcon)
        if not icon.isNull():
            tray.setIcon(icon)
        tray.setToolTip("کارا")
        menu = QMenu(self._parent)
        menu.setObjectName("TrayMenu")
        menu.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        show_action = menu.addAction("نمایش کارا")
        mini_action = menu.addAction("حالت کوچک")
        note_action = menu.addAction("یادداشت سریع")
        clock_action = menu.addAction("ساعت شناور")
        menu.addSeparator()
        quit_action = menu.addAction("خروج")
        show_action.triggered.connect(on_show)
        mini_action.triggered.connect(on_mini_mode)
        note_action.triggered.connect(on_quick_note)
        clock_action.triggered.connect(on_floating_clock)
        quit_action.triggered.connect(on_quit)
        tray.setContextMenu(menu)
        tray.activated.connect(
            lambda reason: on_show()
            if reason
            in {
                QSystemTrayIcon.ActivationReason.Trigger,
                QSystemTrayIcon.ActivationReason.DoubleClick,
            }
            else None
        )
        tray.setVisible(True)
        self._tray = tray
        self._menu = menu
        return True

    def tray_icon(self) -> QSystemTrayIcon | None:
        """Return the live tray icon for notification delivery."""
        return self._tray

    def context_menu(self) -> QMenu | None:
        """Return the tray context menu when the adapter has started."""
        return self._menu

    def show_message(self, title: str, body: str) -> bool:
        """Show a tray balloon when the icon is active and messages are supported."""
        if self._tray is None or not QSystemTrayIcon.supportsMessages():
            return False
        self._tray.showMessage(title, body, QSystemTrayIcon.MessageIcon.Information, 8_000)
        return True

    def stop(self) -> None:
        """Hide and release the tray icon."""
        if self._tray is not None:
            self._tray.setVisible(False)
            self._tray.deleteLater()
            self._tray = None
        self._menu = None
