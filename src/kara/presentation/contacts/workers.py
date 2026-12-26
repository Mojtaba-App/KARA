"""Bounded background reads for the contact table."""

import logging

from PySide6.QtCore import QObject, QRunnable, Signal

from kara.application.contacts.service import ContactService

_logger = logging.getLogger(__name__)


class ContactLoadSignals(QObject):
    """Result signals for one profile-scoped contact page request."""

    loaded = Signal(int, object)
    failed = Signal(int)


class ContactLoadWorker(QRunnable):
    """Fetch one bounded contact page away from the Qt GUI thread."""

    def __init__(
        self,
        request_id: int,
        service: ContactService,
        profile_id: str,
        *,
        query: str,
        category_id: int | None,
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
        self.category_id = category_id
        self.sort_by = sort_by
        self.descending = descending
        self.offset = offset
        self.limit = limit
        self.signals = ContactLoadSignals()

    def run(self) -> None:
        """Fetch and emit a small result page; do not expose database details to the UI."""
        try:
            contacts = self.service.list_contacts(
                self.profile_id,
                query=self.query,
                category_id=self.category_id,
                sort_by=self.sort_by,
                descending=self.descending,
                offset=self.offset,
                limit=self.limit,
            )
        except Exception as exc:
            _logger.error("Contact list request failed (%s).", type(exc).__name__)
            self.signals.failed.emit(self.request_id)
        else:
            self.signals.loaded.emit(self.request_id, contacts)
