"""RTL contact-import preview, mapping, duplicate review, and confirmation dialog."""

from __future__ import annotations

import logging
from pathlib import Path
from threading import Event

from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtGui import QCloseEvent, QShowEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from kara.application.contacts.import_export import (
    CONTACT_IMPORT_FIELDS,
    ContactImportAnalysis,
    ContactImportReport,
    ContactImportService,
    DuplicateChoice,
    DuplicatePolicy,
    suggest_contact_mapping,
)
from kara.infrastructure.import_export.contacts import ContactTablePreview
from kara.presentation.action_icons import apply_action_icon
from kara.presentation.contacts.transfer_workers import (
    ContactAnalysisWorker,
    ContactImportWorker,
    ContactPreviewWorker,
)
from kara.presentation.flow_layout import FlowLayout, wrap_button
from kara.presentation.messages import show_success, show_warning
from kara.presentation.user_errors import persian_duplicate_reason, persian_user_error
from kara.presentation.window_fit import fit_dialog_to_available_screen

_logger = logging.getLogger(__name__)
_PREVIEW_ROW_LIMIT = 10


class ContactImportDialog(QDialog):
    """Guide the user through safe file preview, mapping, validation, and import."""

    def __init__(
        self,
        service: ContactImportService,
        profile_id: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if not profile_id:
            raise ValueError("ContactImportDialog requires an active profile id.")
        self.setObjectName("ContactImportDialog")
        self.setWindowTitle("ورود مخاطبین")
        self.setMinimumSize(480, 360)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._service = service
        self._profile_id = profile_id
        self._path: Path | None = None
        self._preview: ContactTablePreview | None = None
        self._analysis: ContactImportAnalysis | None = None
        self.report: ContactImportReport | None = None
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._worker: ContactPreviewWorker | ContactAnalysisWorker | ContactImportWorker | None = (
            None
        )
        self._work_kind: str | None = None
        self._cancel_event = Event()
        self._close_when_finished = False
        self._header_choice_explicit = False

        self.hint_label = QLabel(
            "فایل CSV، XLSX یا TXT را انتخاب کنید، ستون‌ها را نگاشت کنید و پس از بررسی وارد کنید."
        )
        self.hint_label.setObjectName("ContactTransferHint")
        self.hint_label.setWordWrap(True)

        self.path_input = QLineEdit()
        self.path_input.setObjectName("ContactImportPath")
        self.path_input.setReadOnly(True)
        self.path_input.setAccessibleName("مسیر فایل ورود مخاطبین")
        self.path_input.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.browse_button = QPushButton("انتخاب فایل…")
        self.browse_button.setObjectName("SecondaryAction")
        self.preview_button = QPushButton("پیش‌نمایش فایل")
        self.preview_button.setObjectName("SecondaryAction")
        wrap_button(self.browse_button)
        wrap_button(self.preview_button)

        self.header_checkbox = QCheckBox("رد اول شامل عنوان ستون‌هاست")
        self.header_checkbox.setObjectName("ContactImportHasHeader")
        self.header_checkbox.setChecked(True)
        self.header_checkbox.toggled.connect(self._header_choice_changed)
        self.file_info_label = QLabel("یک فایل CSV، XLSX یا TXT انتخاب کنید.")
        self.file_info_label.setObjectName("ContactImportFileInfo")
        self.file_info_label.setWordWrap(True)

        self.preview_table = QTableWidget(0, 0)
        self.preview_table.setObjectName("ContactImportPreviewTable")
        self.preview_table.setAccessibleName("پیش‌نمایش داده‌های فایل مخاطبین")
        self.preview_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.preview_table.setMinimumHeight(120)
        self.preview_table.setMaximumHeight(190)
        self.preview_table.horizontalHeader().setStretchLastSection(True)

        self.mapping_table = QTableWidget(0, 2)
        self.mapping_table.setObjectName("ContactImportMappingTable")
        self.mapping_table.setAccessibleName("نگاشت ستون‌های فایل به مشخصات مخاطب")
        self.mapping_table.setHorizontalHeaderLabels(["ستون فایل", "فیلد مخاطب"])
        self.mapping_table.verticalHeader().setVisible(False)
        self.mapping_table.horizontalHeader().setStretchLastSection(True)
        self.mapping_table.setMinimumHeight(140)

        self.analyze_button = QPushButton("اعتبارسنجی و بررسی تکراری‌ها")
        self.analyze_button.setObjectName("SecondaryAction")
        self.analyze_button.setEnabled(False)
        wrap_button(self.analyze_button)
        self.validation_label = QLabel("پس از پیش‌نمایش، نگاشت ستون‌ها را بررسی کنید.")
        self.validation_label.setObjectName("ContactImportValidationSummary")
        self.validation_label.setWordWrap(True)
        self.issue_view = QPlainTextEdit()
        self.issue_view.setObjectName("ContactImportIssues")
        self.issue_view.setReadOnly(True)
        self.issue_view.setMaximumHeight(110)
        self.issue_view.hide()

        self.duplicate_table = QTableWidget(0, 3)
        self.duplicate_table.setObjectName("ContactImportDuplicateChoices")
        self.duplicate_table.setHorizontalHeaderLabels(["رد فایل", "موارد مشابه", "تصمیم این مورد"])
        self.duplicate_table.verticalHeader().setVisible(False)
        self.duplicate_table.horizontalHeader().setStretchLastSection(True)
        self.duplicate_table.setMaximumHeight(150)
        self.duplicate_table.hide()

        self.policy_selector = QComboBox()
        self.policy_selector.setObjectName("ContactImportDuplicatePolicy")
        self.policy_selector.setAccessibleName("سیاست مخاطبین تکراری")
        self.policy_selector.addItem("رد موارد تکراری", DuplicatePolicy.SKIP)
        self.policy_selector.addItem("به‌روزرسانی مورد یکتای مشابه", DuplicatePolicy.UPDATE)
        self.policy_selector.addItem("وارد کردن همه به‌عنوان مخاطب جدید", DuplicatePolicy.IMPORT_ALL)
        self.policy_selector.addItem("تصمیم جداگانه برای هر مورد", DuplicatePolicy.ASK_EACH)

        self.status_label = QLabel()
        self.status_label.setObjectName("ContactImportStatus")
        self.status_label.setWordWrap(True)
        self.import_button = QPushButton("تأیید و ورود")
        self.import_button.setObjectName("PrimaryAction")
        self.import_button.setEnabled(False)
        self.cancel_button = QPushButton("بستن")
        self.cancel_button.setObjectName("CancelAction")
        wrap_button(self.import_button)
        wrap_button(self.cancel_button)
        self._refresh_action_icons()

        file_card = self._card()
        file_layout = QVBoxLayout(file_card)
        file_layout.setContentsMargins(12, 10, 12, 10)
        file_layout.setSpacing(8)
        file_layout.addWidget(self.path_input)
        file_actions = FlowLayout(spacing=8)
        file_actions.addWidget(self.browse_button)
        file_actions.addWidget(self.preview_button)
        file_layout.addLayout(file_actions)
        file_layout.addWidget(self.header_checkbox)
        file_layout.addWidget(self.file_info_label)
        file_layout.addWidget(self.preview_table)

        mapping_card = self._card()
        mapping_layout = QVBoxLayout(mapping_card)
        mapping_layout.setContentsMargins(12, 10, 12, 10)
        mapping_layout.setSpacing(8)
        mapping_layout.addWidget(self.mapping_table, 1)
        mapping_layout.addWidget(self.analyze_button, 0, Qt.AlignmentFlag.AlignRight)
        mapping_layout.addWidget(self.validation_label)
        mapping_layout.addWidget(self.issue_view)
        mapping_layout.addWidget(self.duplicate_table)
        policy_row = FlowLayout(spacing=8)
        policy_label = QLabel("سیاست تکراری‌ها:")
        policy_row.addWidget(policy_label)
        policy_row.addWidget(self.policy_selector)
        mapping_layout.addLayout(policy_row)

        host = QWidget()
        host_layout = QVBoxLayout(host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.setSpacing(10)
        host_layout.addWidget(self.hint_label)
        host_layout.addWidget(file_card)
        host_layout.addWidget(mapping_card, 1)

        scroll = QScrollArea()
        scroll.setObjectName("ContactTransferScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(host)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        footer = QHBoxLayout()
        footer.addWidget(self.cancel_button)
        footer.addStretch(1)
        footer.addWidget(self.import_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)
        layout.addWidget(scroll, 1)
        layout.addWidget(self.status_label)
        layout.addLayout(footer)

        self.browse_button.clicked.connect(self._choose_file)
        self.preview_button.clicked.connect(self._load_preview)
        self.analyze_button.clicked.connect(self._analyze)
        self.import_button.clicked.connect(self._commit_import)
        self.cancel_button.clicked.connect(self._cancel_or_close)

    def showEvent(self, event: QShowEvent) -> None:
        """Keep the import dialog and its actions above the taskbar."""
        super().showEvent(event)
        fit_dialog_to_available_screen(self, preferred_width=920, preferred_height=680)

    def set_source_file(self, path: Path) -> None:
        """Select a source path without opening a native file-picker dialog."""
        self._path = Path(path)
        self.path_input.setText(str(self._path))
        self._preview = None
        self._analysis = None
        self.report = None
        self._header_choice_explicit = False
        self.header_checkbox.blockSignals(True)
        self.header_checkbox.setChecked(True)
        self.header_checkbox.blockSignals(False)
        self.mapping_table.setRowCount(0)
        self.preview_table.setRowCount(0)
        self.analyze_button.setEnabled(False)
        self.import_button.setEnabled(False)
        self.validation_label.setText("برای خواندن فایل، پیش‌نمایش را اجرا کنید.")

    def _card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("ContactTransferCard")
        return card

    def _refresh_action_icons(self) -> None:
        apply_action_icon(self.browse_button, "folder")
        apply_action_icon(self.preview_button, "view")
        apply_action_icon(self.analyze_button, "check")
        apply_action_icon(self.import_button, "import")

    def _choose_file(self) -> None:
        filename, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "انتخاب فایل مخاطبین",
            "",
            "Contact files (*.csv *.xlsx *.txt);;CSV (*.csv);;Excel (*.xlsx);;Text (*.txt)",
        )
        if filename:
            self.set_source_file(Path(filename))
            self._load_preview()

    def _header_choice_changed(self, _checked: bool) -> None:
        self._header_choice_explicit = True

    def _load_preview(self) -> None:
        if self._work_kind is not None:
            return
        if self._path is None:
            self._choose_file()
            if self._path is None:
                return
        header_choice = (
            self.header_checkbox.isChecked()
            if self._header_choice_explicit or self._preview is not None
            else None
        )
        worker = ContactPreviewWorker(self._path, header_choice)
        self._start_worker(worker, "preview")

    def _analyze(self) -> None:
        if self._preview is None or self._work_kind is not None:
            return
        worker = ContactAnalysisWorker(
            self._preview,
            self._selected_mapping(),
            self._service,
            self._profile_id,
            self._cancel_event,
        )
        self._cancel_event = Event()
        worker.cancelled = self._cancel_event
        self._start_worker(worker, "analysis")

    def _selected_mapping(self) -> dict[int, str]:
        mapping: dict[int, str] = {}
        for row in range(self.mapping_table.rowCount()):
            combo = self.mapping_table.cellWidget(row, 1)
            if isinstance(combo, QComboBox):
                value = combo.currentData()
                if isinstance(value, str) and value:
                    mapping[row] = value
        return mapping

    def _commit_import(self) -> None:
        if self._analysis is None or self._work_kind is not None:
            return
        policy_value = self.policy_selector.currentData()
        try:
            policy = DuplicatePolicy(policy_value)
        except (TypeError, ValueError):
            return
        decisions: dict[int, DuplicateChoice] = {}
        if policy is DuplicatePolicy.ASK_EACH:
            for row, duplicate in enumerate(self._analysis.duplicates):
                combo = self.duplicate_table.cellWidget(row, 2)
                if isinstance(combo, QComboBox):
                    choice_value = combo.currentData()
                    try:
                        choice = DuplicateChoice(choice_value)
                    except (TypeError, ValueError):
                        continue
                    decisions[duplicate.source_row] = choice
        self._cancel_event = Event()
        worker = ContactImportWorker(
            self._service,
            self._profile_id,
            self._analysis.validation.valid_rows,
            policy,
            self._analysis.validation.issues,
            decisions,
            self._cancel_event,
        )
        self._start_worker(worker, "import")

    def _start_worker(
        self,
        worker: ContactPreviewWorker | ContactAnalysisWorker | ContactImportWorker,
        kind: str,
    ) -> None:
        self._worker = worker
        self._work_kind = kind
        self.status_label.setText("در حال انجام عملیات؛ برنامه همچنان پاسخ‌گو است…")
        worker.signals.completed.connect(self._worker_completed)
        worker.signals.failed.connect(self._worker_failed)
        self.preview_button.setEnabled(False)
        self.browse_button.setEnabled(False)
        self.analyze_button.setEnabled(False)
        self.import_button.setEnabled(False)
        self.cancel_button.setText("لغو عملیات")
        self._pool.start(worker)

    def _worker_completed(self, payload: object) -> None:
        kind = self._work_kind
        self._worker = None
        self._work_kind = None
        self.preview_button.setEnabled(True)
        self.browse_button.setEnabled(True)
        self.cancel_button.setText("بستن")
        self.cancel_button.setEnabled(True)
        if kind == "preview" and isinstance(payload, ContactTablePreview):
            self._preview = payload
            self._analysis = None
            self.header_checkbox.blockSignals(True)
            self.header_checkbox.setChecked(payload.has_header)
            self.header_checkbox.blockSignals(False)
            self._populate_preview(payload)
            self.analyze_button.setEnabled(True)
            self.import_button.setEnabled(False)
            encoding = payload.encoding
            delimiter = "TAB" if payload.delimiter == "\t" else payload.delimiter or "—"
            self.file_info_label.setText(
                f"کدگذاری: {encoding} | جداکننده: {delimiter} | "
                f"{len(payload.rows)} ردیف داده | {len(payload.columns)} ستون"
            )
            self.status_label.setText("پیش‌نمایش آماده است؛ نگاشت را بررسی و تحلیل کنید.")
        elif kind == "analysis" and isinstance(payload, ContactImportAnalysis):
            self._analysis = payload
            validation = payload.validation
            self.validation_label.setText(
                f"ردیف معتبر: {len(validation.valid_rows)} | "
                f"ردیف نامعتبر: {len(validation.issues)} | "
                f"ردیف‌های دارای موارد مشابه: {len(payload.duplicates)}"
            )
            self.issue_view.setPlainText(
                "\n".join(
                    f"رد {issue.source_row}: {persian_user_error(issue.message)}"
                    for issue in validation.issues[:20]
                )
            )
            self.issue_view.setVisible(bool(validation.issues))
            self._populate_duplicates(payload)
            self.import_button.setEnabled(bool(validation.valid_rows))
            self.status_label.setText("اعتبارسنجی کامل شد؛ برای اعمال تغییرات تأیید کنید.")
        elif kind == "import" and isinstance(payload, ContactImportReport):
            self.report = payload
            if self._close_when_finished:
                self.accept()
                return
            show_success(
                self,
                "گزارش ورود مخاطبین",
                f"ایجادشده: {payload.created}\n"
                f"به‌روزشده: {payload.updated}\n"
                f"رد تکراری‌ها: {payload.skipped_duplicates}\n"
                f"تکراری‌های مبهم: {payload.ambiguous_duplicates}\n"
                f"دسته‌بندی جدید: {payload.categories_created}\n"
                f"ردیف نامعتبر: {len(payload.invalid_rows)}",
            )
            self.accept()

    def _worker_failed(self, message: str) -> None:
        kind = self._work_kind
        self._worker = None
        self._work_kind = None
        self.preview_button.setEnabled(True)
        self.browse_button.setEnabled(True)
        self.analyze_button.setEnabled(self._preview is not None)
        self.import_button.setEnabled(
            self._analysis is not None and bool(self._analysis.validation.valid_rows)
        )
        self.cancel_button.setText("بستن")
        self.cancel_button.setEnabled(True)
        self.status_label.setText(message)
        if self._close_when_finished:
            self.reject()
            return
        if self._cancel_event.is_set():
            return
        if kind != "analysis":
            show_warning(self, "ورود مخاطبین انجام نشد", message)

    def _populate_preview(self, preview: ContactTablePreview) -> None:
        self.preview_table.setColumnCount(len(preview.columns))
        self.preview_table.setHorizontalHeaderLabels(list(preview.columns))
        preview_count = min(len(preview.rows), _PREVIEW_ROW_LIMIT)
        self.preview_table.setRowCount(preview_count)
        for row in range(preview_count):
            values = preview.rows[row]
            for column in range(len(preview.columns)):
                value = values[column] if column < len(values) else ""
                self.preview_table.setItem(row, column, QTableWidgetItem(value))
        self.mapping_table.setRowCount(len(preview.columns))
        self.mapping_table.setVerticalHeaderLabels(
            [str(index + 1) for index in range(len(preview.columns))]
        )
        suggested = suggest_contact_mapping(preview.columns)
        for index, name in enumerate(preview.columns):
            self.mapping_table.setItem(index, 0, QTableWidgetItem(name))
            combo = QComboBox()
            combo.addItem("نادیده‌گرفتن", "")
            for field, label in CONTACT_IMPORT_FIELDS:
                combo.addItem(label, field)
            default_field = suggested.get(index)
            current_index = combo.findData(default_field) if default_field is not None else 0
            combo.setCurrentIndex(max(current_index, 0))
            self.mapping_table.setCellWidget(index, 1, combo)

    def _populate_duplicates(self, analysis: ContactImportAnalysis) -> None:
        self.duplicate_table.setRowCount(len(analysis.duplicates))
        for index, duplicate in enumerate(analysis.duplicates):
            self.duplicate_table.setItem(index, 0, QTableWidgetItem(str(duplicate.source_row)))
            candidates = "; ".join(
                (
                    f"{candidate.full_name} ("
                    f"{'، '.join(persian_duplicate_reason(reason) for reason in candidate.reasons)}"
                    ")"
                )
                for candidate in duplicate.candidates
            )
            self.duplicate_table.setItem(index, 1, QTableWidgetItem(candidates))
            choice = QComboBox()
            choice.addItem("رد این ردیف", DuplicateChoice.SKIP)
            choice.addItem("وارد کردن به‌عنوان جدید", DuplicateChoice.IMPORT_NEW)
            choice.addItem("به‌روزرسانی مورد مشابه", DuplicateChoice.UPDATE)
            if len(duplicate.candidates) != 1:
                update_index = choice.findData(DuplicateChoice.UPDATE)
                if update_index >= 0:
                    choice.setItemText(update_index, "به‌روزرسانی فقط در صورت یکتایی")
            self.duplicate_table.setCellWidget(index, 2, choice)
        self.duplicate_table.setVisible(bool(analysis.duplicates))

    def _cancel_or_close(self) -> None:
        if self._work_kind == "import":
            self._cancel_event.set()
            self.cancel_button.setEnabled(False)
            self.status_label.setText("درخواست لغو ثبت شد؛ تراکنش در حال بازگشت است…")
            return
        if self._work_kind == "analysis":
            self._cancel_event.set()
            self.status_label.setText("تحلیل در حال لغو است…")
            return
        if self._work_kind == "preview":
            self._pool.clear()
        self.reject()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Never close while an import transaction is still resolving cancellation."""
        if self._work_kind == "import":
            self._close_when_finished = True
            self._cancel_event.set()
            self.cancel_button.setEnabled(False)
            self.status_label.setText("لغو ثبت شد؛ پس از بازگشت تراکنش پنجره بسته می‌شود.")
            event.ignore()
            return
        super().closeEvent(event)
