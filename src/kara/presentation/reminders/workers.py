"""Background reminder listing away from the Qt GUI thread."""

import logging

from PySide6.QtCore import QObject, QRunnable, Signal

from kara.application.reminders.service import ReminderService

_logger = logging.getLogger(__name__)


class ReminderLoadSignals(QObject):
    """Result signals for one profile-scoped reminder page request."""

    loaded = Signal(int, object)
    failed = Signal(int)


class ReminderLoadWorker(QRunnable):
    """Fetch one bounded reminder page away from the Qt GUI thread."""

    def __init__(
        self,
        request_id: int,
        service: ReminderService,
        profile_id: str,
        *,
        query: str,
        view: str,
        sort_by: str,
        descending: bool,
        offset: int,
        limit: int,
    ) -> None:
        super().__init__()
        self.request_id = request_id
        self.service = service
        self.profile_id = profile_id
        self.query = query
        self.view = view
        self.sort_by = sort_by
        self.descending = descending
        self.offset = offset
        self.limit = limit
        self.signals = ReminderLoadSignals()

    def run(self) -> None:
        """Fetch and emit a small result page; do not expose database details to the UI."""
        try:
            reminders = self.service.list_reminders(
                self.profile_id,
                query=self.query,
                view=self.view,
                sort_by=self.sort_by,
                descending=self.descending,
                offset=self.offset,
                limit=self.limit,
            )
        except Exception as exc:
            _logger.error("Reminder list request failed (%s).", type(exc).__name__)
            self.signals.failed.emit(self.request_id)
        else:
            self.signals.loaded.emit(self.request_id, reminders)
