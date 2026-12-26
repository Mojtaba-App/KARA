"""Capability-based notification adapters for due reminders."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QWidget


@dataclass(frozen=True, slots=True)
class NotificationCapability:
    """Whether a platform can deliver OS notifications right now."""

    supported: bool
    channel: str
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class NotificationResult:
    """Outcome of one notification attempt without reminder content in diagnostics."""

    delivered: bool
    channel: str
    fallback_used: bool = False
    reason: str | None = None


class NotificationAdapter(Protocol):
    """Port for delivering a due-reminder notice."""

    def capability(self) -> NotificationCapability:
        """Report whether this adapter can show a system notification."""

    def notify(self, title: str, body: str) -> NotificationResult:
        """Show one notification; never log the title or body."""


class UnsupportedNotificationAdapter:
    """Adapter used when the current platform cannot show OS notifications."""

    def __init__(self, reason: str = "System notifications are not available.") -> None:
        self._reason = reason

    def capability(self) -> NotificationCapability:
        """Always report the notification channel as unsupported."""
        return NotificationCapability(supported=False, channel="unsupported", reason=self._reason)

    def notify(self, title: str, body: str) -> NotificationResult:
        """Refuse OS delivery so the caller can use an in-app fallback."""
        del title, body
        return NotificationResult(
            delivered=False,
            channel="unsupported",
            reason=self._reason,
        )


class RecordingNotificationAdapter:
    """Test adapter that records deliveries without showing a system notice."""

    def __init__(self, *, supported: bool = True) -> None:
        self._supported = supported
        self.messages: list[tuple[str, str]] = []

    def capability(self) -> NotificationCapability:
        """Return the configured test capability."""
        if self._supported:
            return NotificationCapability(supported=True, channel="recording")
        return NotificationCapability(
            supported=False,
            channel="unsupported",
            reason="Recording adapter is configured as unsupported.",
        )

    def notify(self, title: str, body: str) -> NotificationResult:
        """Store the message when supported; otherwise report failure."""
        if not self._supported:
            return NotificationResult(
                delivered=False,
                channel="unsupported",
                reason="Recording adapter is configured as unsupported.",
            )
        self.messages.append((title, body))
        return NotificationResult(delivered=True, channel="recording")


class InAppNotificationAdapter:
    """Fallback that asks the presentation layer to show an in-app notice."""

    def __init__(self, presenter: Callable[[str, str], None]) -> None:
        self._presenter = presenter

    def capability(self) -> NotificationCapability:
        """In-app notices are always available while the window is running."""
        return NotificationCapability(supported=True, channel="in_app")

    def notify(self, title: str, body: str) -> NotificationResult:
        """Present the notice through the injected callback."""
        self._presenter(title, body)
        return NotificationResult(delivered=True, channel="in_app", fallback_used=True)


class QtTrayNotificationAdapter:
    """Windows/Qt tray balloon adapter that never claims success when unsupported."""

    def __init__(
        self,
        parent: QWidget | None = None,
        tray_icon: QSystemTrayIcon | None = None,
    ) -> None:
        self._parent = parent
        self._tray: QSystemTrayIcon | None = tray_icon

    def capability(self) -> NotificationCapability:
        """Report whether Qt can show a system-tray notification."""
        if QApplication.instance() is None:
            return NotificationCapability(
                supported=False,
                channel="qt_tray",
                reason="A Qt application instance is required for tray notifications.",
            )
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return NotificationCapability(
                supported=False,
                channel="qt_tray",
                reason="The current platform does not expose a system tray.",
            )
        if not QSystemTrayIcon.supportsMessages():
            return NotificationCapability(
                supported=False,
                channel="qt_tray",
                reason="The current platform tray does not support messages.",
            )
        return NotificationCapability(supported=True, channel="qt_tray")

    def notify(self, title: str, body: str) -> NotificationResult:
        """Show a tray message when the capability is present."""
        capability = self.capability()
        if not capability.supported:
            return NotificationResult(
                delivered=False,
                channel=capability.channel,
                reason=capability.reason,
            )
        tray = self._ensure_tray()
        tray.showMessage(title, body, QSystemTrayIcon.MessageIcon.Information, 8_000)
        return NotificationResult(delivered=True, channel="qt_tray")

    def set_tray_icon(self, tray_icon: QSystemTrayIcon | None) -> None:
        """Reuse the application tray icon when the shell owns tray lifecycle."""
        if tray_icon is not None:
            self._tray = tray_icon

    def _ensure_tray(self) -> QSystemTrayIcon:
        if self._tray is None:
            application = QApplication.instance()
            icon = application.windowIcon() if isinstance(application, QApplication) else None
            self._tray = QSystemTrayIcon(self._parent)
            if icon is not None and not icon.isNull():
                self._tray.setIcon(icon)
            elif isinstance(application, QApplication):
                style = application.style()
                self._tray.setIcon(style.standardIcon(style.StandardPixmap.SP_ComputerIcon))
            self._tray.setVisible(True)
        return self._tray


class CompositeNotificationAdapter:
    """Try the OS adapter first, then an in-app fallback when OS delivery fails."""

    def __init__(self, primary: NotificationAdapter, fallback: NotificationAdapter) -> None:
        self._primary = primary
        self._fallback = fallback

    def capability(self) -> NotificationCapability:
        """Prefer the OS capability and otherwise describe the fallback."""
        primary = self._primary.capability()
        if primary.supported:
            return primary
        fallback = self._fallback.capability()
        return NotificationCapability(
            supported=fallback.supported,
            channel=fallback.channel,
            reason=primary.reason,
        )

    def notify(self, title: str, body: str) -> NotificationResult:
        """Deliver through the OS adapter or the in-app fallback."""
        primary = self._primary.notify(title, body)
        if primary.delivered:
            return primary
        fallback = self._fallback.notify(title, body)
        return NotificationResult(
            delivered=fallback.delivered,
            channel=fallback.channel,
            fallback_used=True,
            reason=primary.reason,
        )


def create_default_notification_adapter(
    parent: QWidget | None,
    in_app_presenter: Callable[[str, str], None],
    tray_icon: QSystemTrayIcon | None = None,
) -> CompositeNotificationAdapter:
    """Build the production adapter: Qt tray when possible, otherwise in-app."""
    return CompositeNotificationAdapter(
        QtTrayNotificationAdapter(parent, tray_icon),
        InAppNotificationAdapter(in_app_presenter),
    )
