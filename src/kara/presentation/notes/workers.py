"""Background note listing, autosave, and recovery writes."""

import logging

from PySide6.QtCore import QObject, QRunnable, Signal

from kara.application.notes.service import NoteService
from kara.domain.notes import NoteDraft

_logger = logging.getLogger(__name__)


class NoteLoadSignals(QObject):
    """Result signals for one profile-scoped note page request."""

    loaded = Signal(int, object)
    failed = Signal(int)


class NoteSaveSignals(QObject):
    """Result signals for one autosave or recovery write."""

    saved = Signal(int, object)
    recovered = Signal(int)
    failed = Signal(int)


class NoteLoadWorker(QRunnable):
    """Fetch one bounded note page away from the Qt GUI thread."""

    def __init__(
        self,
        request_id: int,
        service: NoteService,
        profile_id: str,
        *,
        query: str,
        category_id: int | None,
        favorites_only: bool,
        pinned_only: bool,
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
        self.category_id = category_id
        self.favorites_only = favorites_only
        self.pinned_only = pinned_only
        self.view = view
        self.sort_by = sort_by
        self.descending = descending
        self.offset = offset
        self.limit = limit
        self.signals = NoteLoadSignals()

    def run(self) -> None:
        """Fetch and emit a small result page; do not expose database details to the UI."""
        try:
            notes = self.service.list_notes(
                self.profile_id,
                query=self.query,
                category_id=self.category_id,
                favorites_only=self.favorites_only,
                pinned_only=self.pinned_only,
                view=self.view,
                sort_by=self.sort_by,
                descending=self.descending,
                offset=self.offset,
                limit=self.limit,
            )
        except Exception as exc:
            _logger.error("Note list request failed (%s).", type(exc).__name__)
            self.signals.failed.emit(self.request_id)
        else:
            self.signals.loaded.emit(self.request_id, notes)


class NoteSaveWorker(QRunnable):
    """Persist one note away from the Qt GUI thread."""

    def __init__(
        self,
        request_id: int,
        service: NoteService,
        profile_id: str,
        draft: NoteDraft,
        *,
        note_id: int | None,
        tags: tuple[str, ...],
    ) -> None:
        super().__init__()
        self.request_id = request_id
        self.service = service
        self.profile_id = profile_id
        self.draft = draft
        self.note_id = note_id
        self.tags = tags
        self.signals = NoteSaveSignals()

    def run(self) -> None:
        """Save the note and emit the stored row or a failure signal."""
        try:
            note = self.service.save_note(
                self.profile_id,
                self.draft,
                note_id=self.note_id,
                tags=self.tags,
            )
        except Exception as exc:
            _logger.error("Note autosave failed (%s).", type(exc).__name__)
            self.signals.failed.emit(self.request_id)
        else:
            self.signals.saved.emit(self.request_id, note)


class NoteRecoveryWorker(QRunnable):
    """Persist an interrupted-save snapshot away from the Qt GUI thread."""

    def __init__(
        self,
        request_id: int,
        service: NoteService,
        profile_id: str,
        *,
        note_id: int | None,
        title: str,
        body_html: str,
        category_id: int | None,
        color: str | None,
        tags: tuple[str, ...],
        is_favorite: bool,
        is_pinned: bool,
        is_archived: bool,
    ) -> None:
        super().__init__()
        self.request_id = request_id
        self.service = service
        self.profile_id = profile_id
        self.note_id = note_id
        self.title = title
        self.body_html = body_html
        self.category_id = category_id
        self.color = color
        self.tags = tags
        self.is_favorite = is_favorite
        self.is_pinned = is_pinned
        self.is_archived = is_archived
        self.signals = NoteSaveSignals()

    def run(self) -> None:
        """Write the recovery snapshot without changing the canonical note."""
        try:
            self.service.save_recovery(
                self.profile_id,
                note_id=self.note_id,
                title=self.title,
                body_html=self.body_html,
                category_id=self.category_id,
                color=self.color,
                tags=self.tags,
                is_favorite=self.is_favorite,
                is_pinned=self.is_pinned,
                is_archived=self.is_archived,
            )
        except Exception as exc:
            _logger.error("Note recovery snapshot failed (%s).", type(exc).__name__)
            self.signals.failed.emit(self.request_id)
        else:
            self.signals.recovered.emit(self.request_id)
