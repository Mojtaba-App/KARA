"""Periodic due-reminder polling and notification delivery."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QTimer, Signal

from kara.application.reminders.service import ReminderService
from kara.domain.reminders import format_local_due
from kara.infrastructure.platform.notifications import NotificationAdapter

_logger = logging.getLogger(__name__)


class ReminderScheduler(QObject):
    """Poll due reminders on the GUI thread and deliver notices through an adapter."""

    notified = Signal(int)
    due_state_changed = Signal()

    def __init__(
        self,
        service: ReminderService,
        profile_id: str,
        adapter: NotificationAdapter,
        parent: QObject | None = None,
        *,
        interval_ms: int = 15_000,
    ) -> None:
        super().__init__(parent)
        if not profile_id:
            raise ValueError("ReminderScheduler requires an explicit active profile id.")
        self._service = service
        self._profile_id = profile_id
        self._adapter = adapter
        self._timer = QTimer(self)
        self._timer.setInterval(interval_ms)
        self._timer.timeout.connect(self.poll)
        self._lock_privacy = False

    @property
    def capability_supported(self) -> bool:
        """Return whether the notification adapter currently supports delivery."""
        return self._adapter.capability().supported

    def start(self) -> None:
        """Begin polling and immediately process any already-due reminders."""
        self._service.purge_expired_activity()
        self.poll()
        self._timer.start()

    def stop(self) -> None:
        """Stop due-time polling during shutdown."""
        self._timer.stop()

    def set_lock_privacy(self, enabled: bool) -> None:
        """Hide reminder titles in notifications while the application is locked."""
        self._lock_privacy = enabled

    def set_profile_id(self, profile_id: str) -> None:
        """Poll due reminders for another active local profile."""
        if not profile_id:
            raise ValueError("ReminderScheduler requires an explicit active profile id.")
        self._profile_id = profile_id
        self.poll()

    def poll(self) -> None:
        """Notify each newly due reminder once for its current effective due time."""
        try:
            due = self._service.due_notifications(self._profile_id)
        except Exception as exc:
            _logger.error("Reminder due-time poll failed (%s).", type(exc).__name__)
            return
        changed = False
        for reminder in due:
            if self._lock_privacy:
                title = "یادآوری کارا"
                body = "یک یادآوری سررسید شده است."
            else:
                title = reminder.title
                body = format_local_due(reminder.due_at_utc, reminder.timezone_id)
            result = self._adapter.notify(title, body)
            if not result.delivered:
                _logger.warning(
                    "Reminder notification was not delivered on channel %s.",
                    result.channel,
                )
                continue
            try:
                self._service.mark_notified(self._profile_id, reminder.id)
            except Exception as exc:
                _logger.error("Reminder notify mark failed (%s).", type(exc).__name__)
                continue
            self.notified.emit(reminder.id)
            changed = True
        if changed:
            self.due_state_changed.emit()
