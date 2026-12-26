"""Background file parsing, duplicate analysis, import, and export jobs."""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from pathlib import Path
from threading import Event

from PySide6.QtCore import QObject, QRunnable, Signal

from kara.application.contacts.import_export import (
    ContactExportCancelled,
    ContactExportReport,
    ContactExportService,
    ContactImportAnalysis,
    ContactImportError,
    ContactImportService,
    DuplicateChoice,
    DuplicatePolicy,
    ImportValidationIssue,
    MappedContactRow,
    validate_contact_mapping,
)
from kara.infrastructure.import_export.contacts import (
    ContactFileError,
    ContactFileFormat,
    ContactTablePreview,
    read_contact_table,
)
from kara.presentation.user_errors import persian_user_error

_logger = logging.getLogger(__name__)


class TransferSignals(QObject):
    """Result and safe failure signals for one transfer worker."""

    completed = Signal(object)
    failed = Signal(str)


class ContactPreviewWorker(QRunnable):
    """Read and validate the shape of one source file outside the GUI thread."""

    def __init__(self, path: Path, first_row_is_header: bool | None = None) -> None:
        super().__init__()
        self.path = path
        self.first_row_is_header = first_row_is_header
        self.signals = TransferSignals()

    def run(self) -> None:
        """Parse one bounded contact file and emit its preview metadata."""
        try:
            preview = read_contact_table(
                self.path,
                first_row_is_header=self.first_row_is_header,
            )
        except ContactFileError as exc:
            self.signals.failed.emit(persian_user_error(exc))
        except Exception as exc:
            _logger.error("Contact preview failed (%s).", type(exc).__name__)
            self.signals.failed.emit(
                persian_user_error("The selected file could not be previewed safely.")
            )
        else:
            self.signals.completed.emit(preview)


class ContactAnalysisWorker(QRunnable):
    """Map and validate every row, then fetch duplicate evidence off the GUI thread."""

    def __init__(
        self,
        preview: ContactTablePreview,
        mapping: Mapping[int, str],
        service: ContactImportService,
        profile_id: str,
        cancelled: Event,
    ) -> None:
        super().__init__()
        self.preview = preview
        self.mapping = dict(mapping)
        self.service = service
        self.profile_id = profile_id
        self.cancelled = cancelled
        self.signals = TransferSignals()

    def run(self) -> None:
        """Validate mapped rows and duplicate candidates without database writes."""
        try:
            validation = validate_contact_mapping(self.preview, self.mapping)
            duplicates = self.service.find_duplicates(
                self.profile_id,
                validation.valid_rows,
                cancelled=self.cancelled.is_set,
            )
            result = ContactImportAnalysis(validation, duplicates)
        except ContactImportError as exc:
            self.signals.failed.emit(persian_user_error(exc))
        except Exception as exc:
            _logger.error("Contact import analysis failed (%s).", type(exc).__name__)
            self.signals.failed.emit(
                persian_user_error("Contact rows could not be analyzed safely.")
            )
        else:
            self.signals.completed.emit(result)


class ContactImportWorker(QRunnable):
    """Commit one prevalidated import atomically in a worker thread."""

    def __init__(
        self,
        service: ContactImportService,
        profile_id: str,
        rows: Sequence[MappedContactRow],
        policy: DuplicatePolicy,
        invalid_rows: Sequence[ImportValidationIssue],
        decisions: Mapping[int, DuplicateChoice],
        cancelled: Event,
    ) -> None:
        super().__init__()
        self.service = service
        self.profile_id = profile_id
        self.rows = tuple(rows)
        self.policy = policy
        self.invalid_rows = tuple(invalid_rows)
        self.decisions = dict(decisions)
        self.cancelled = cancelled
        self.signals = TransferSignals()

    def run(self) -> None:
        """Apply the import; a cancellation or failed row rolls back the full transaction."""
        try:
            report = self.service.import_contacts(
                self.profile_id,
                self.rows,
                policy=self.policy,
                invalid_rows=self.invalid_rows,
                decisions=self.decisions,
                cancelled=self.cancelled.is_set,
            )
        except (ContactImportError, ValueError) as exc:
            self.signals.failed.emit(persian_user_error(exc))
        except Exception as exc:
            _logger.error("Contact import failed safely (%s).", type(exc).__name__)
            self.signals.failed.emit(
                persian_user_error("The import failed; no partial records were saved.")
            )
        else:
            self.signals.completed.emit(report)


class ContactExportWorker(QRunnable):
    """Write one selected/filtered/all export away from the GUI thread."""

    def __init__(
        self,
        service: ContactExportService,
        profile_id: str,
        destination: Path,
        file_format: ContactFileFormat,
        fields: Sequence[str],
        *,
        query: str = "",
        category_id: int | None = None,
        contact_ids: Sequence[int] | None = None,
        overwrite: bool = False,
        cancelled: Event,
    ) -> None:
        super().__init__()
        self.service = service
        self.profile_id = profile_id
        self.destination = destination
        self.file_format = file_format
        self.fields = tuple(fields)
        self.query = query
        self.category_id = category_id
        self.contact_ids = tuple(contact_ids) if contact_ids is not None else None
        self.overwrite = overwrite
        self.cancelled = cancelled
        self.signals = TransferSignals()

    def run(self) -> None:
        """Generate and atomically install one export file."""
        try:
            report: ContactExportReport = self.service.export_contacts(
                self.profile_id,
                self.destination,
                self.file_format,
                self.fields,
                query=self.query,
                category_id=self.category_id,
                contact_ids=self.contact_ids,
                overwrite=self.overwrite,
                cancelled=self.cancelled.is_set,
            )
        except (
            ContactExportCancelled,
            ContactImportError,
            ContactFileError,
            OSError,
            ValueError,
        ) as exc:
            self.signals.failed.emit(persian_user_error(exc))
        except Exception as exc:
            _logger.error("Contact export failed safely (%s).", type(exc).__name__)
            self.signals.failed.emit(
                persian_user_error("The export failed; the destination was not replaced.")
            )
        else:
            self.signals.completed.emit(report)
