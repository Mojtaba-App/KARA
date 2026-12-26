"""Periodic care notifications while the application window is running."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QObject, QTimer, Signal

from kara.infrastructure.platform.notifications import NotificationAdapter

_logger = logging.getLogger(__name__)

ENGAGEMENT_TITLE = "کارا"
_HOUR_MS = 3_600_000
_SAVE_NOTES = "یادداشت‌ها را ذخیره کردی؟"
_SAVE_ALL = "همه چیز را ذخیره کردی؟"
_SET_PASSWORD = "برای امنیت بهتر رمز عبور بگذارید."
_FINISH_REMINDERS = "یادآوری‌ها را کامل کردی؟"


@dataclass(frozen=True, slots=True)
class EngagementContext:
    """Non-sensitive facts used to choose the next care notice."""

    notes_unsaved: bool = False
    lock_enabled: bool = False
    incomplete_reminders: int = 0


def engagement_interval_ms(per_hour: int) -> int:
    """Return the delay between care notices for a bounded hourly cadence."""
    if per_hour < 1:
        raise ValueError("Engagement cadence must be at least once per hour.")
    return max(_HOUR_MS // per_hour, 1)


def eligible_engagement_messages(context: EngagementContext) -> tuple[str, ...]:
    """Return the currently relevant care messages, without personal content."""
    messages = [_SAVE_NOTES]
    if not context.lock_enabled:
        messages.append(_SET_PASSWORD)
    if context.incomplete_reminders > 0:
        messages.append(_FINISH_REMINDERS)
    messages.append(_SAVE_ALL)
    return tuple(messages)


def select_engagement_message(
    context: EngagementContext,
    previous_body: str | None = None,
) -> str:
    """Pick the next care message, preferring unsaved-note recovery when needed."""
    if context.notes_unsaved:
        return _SAVE_NOTES
    options = eligible_engagement_messages(context)
    if previous_body in options and len(options) > 1:
        index = (options.index(previous_body) + 1) % len(options)
        return options[index]
    return options[0]


class EngagementNotifier(QObject):
    """Deliver rotating Windows care notices on a profile-owned cadence."""

    notified = Signal(str)

    def __init__(
        self,
        adapter: NotificationAdapter | None,
        context_provider: Callable[[], EngagementContext],
        parent: QObject | None = None,
        *,
        interval_ms: int | None = None,
    ) -> None:
        super().__init__(parent)
        self._adapter = adapter
        self._context_provider = context_provider
        self._enabled = True
        self._per_hour = 3
        self._paused = False
        self._started = False
        self._override_interval_ms = interval_ms
        self._last_body: str | None = None
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.poll)
        self._sync_timer()

    @property
    def last_body(self) -> str | None:
        """Return the last successfully delivered care message."""
        return self._last_body

    def start(self) -> None:
        """Begin cadence polling without showing a notice at launch."""
        self._started = True
        self._sync_timer()

    def stop(self) -> None:
        """Stop care notices during shutdown."""
        self._started = False
        self._timer.stop()

    def set_paused(self, paused: bool) -> None:
        """Pause notices while the application is locked."""
        self._paused = paused
        self._sync_timer()

    def set_adapter(self, adapter: NotificationAdapter | None) -> None:
        """Replace the delivery adapter after notification preferences change."""
        self._adapter = adapter

    def apply_settings(self, *, enabled: bool, per_hour: int) -> None:
        """Apply the saved enable flag and hourly cadence."""
        self._enabled = enabled
        self._per_hour = per_hour
        self._sync_timer()

    def poll(self) -> None:
        """Show one relevant care notice when delivery is currently allowed."""
        if not self._enabled or self._paused or self._adapter is None:
            return
        capability = self._adapter.capability()
        if not capability.supported:
            _logger.warning(
                "Engagement notification skipped because channel %s is unsupported.",
                capability.channel,
            )
            return
        try:
            context = self._context_provider()
        except Exception as exc:
            _logger.error("Engagement context lookup failed (%s).", type(exc).__name__)
            return
        body = select_engagement_message(context, self._last_body)
        result = self._adapter.notify(ENGAGEMENT_TITLE, body)
        if not result.delivered:
            _logger.warning(
                "Engagement notification was not delivered on channel %s.",
                result.channel,
            )
            return
        self._last_body = body
        self.notified.emit(body)

    def _sync_timer(self) -> None:
        interval = self._override_interval_ms
        if interval is None:
            interval = engagement_interval_ms(self._per_hour)
        self._timer.setInterval(interval)
        if self._started and self._enabled and not self._paused and self._adapter is not None:
            self._timer.start()
            return
        self._timer.stop()
