"""Asynchronous, profile-scoped contact export dialog."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from threading import Event
from typing import Final

from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtGui import QCloseEvent, QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from kara.application.contacts.import_export import (
    CONTACT_EXPORT_FIELDS,
    ContactExportReport,
    ContactExportService,
)
from kara.infrastructure.import_export.contacts import ContactFileFormat
from kara.presentation.action_icons import apply_action_icon
from kara.presentation.contacts.transfer_workers import ContactExportWorker
from kara.presentation.flow_layout import FlowLayout, wrap_button
from kara.presentation.messages import MessageKind, ask_confirm, show_warning
from kara.presentation.window_fit import fit_dialog_to_available_screen

_FORMATS: Final[tuple[tuple[str, ContactFileFormat], ...]] = (
    ("CSV (Excel و صفحه‌گسترده)", ContactFileFormat.CSV),
    ("Excel (XLSX)", ContactFileFormat.XLSX),
    ("متن جدولی (TXT)", ContactFileFormat.TXT),
)
_SCOPE_ALL: Final = "all"
_SCOPE_SELECTED: Final = "selected"
_SCOPE_FILTERED: Final = "filtered"
_SCOPE_CATEGORY: Final = "category"


class ContactExportDialog(QDialog):
    """Let the user choose scope, columns, format, and destination safely."""

    def __init__(
        self,
        service: ContactExportService,
        profile_id: str,
        categories: tuple[tuple[int, str], ...],
        selected_contact_ids: tuple[int, ...] = (),
        *,
        query: str = "",
        current_category_id: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if not profile_id:
            raise ValueError("ContactExportDialog requires an active profile id.")
        self.setObjectName("ContactExportDialog")
        self.setWindowTitle("خروجی مخاطبین")
        self.setMinimumSize(420, 360)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._service = service
        self._profile_id = profile_id
        self._categories = categories
        self._selected_contact_ids = tuple(dict.fromkeys(selected_contact_ids))
        self._query = query.strip()
        self._current_category_id = current_category_id
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._worker: ContactExportWorker | None = None
        self._cancel_event = Event()
        self._close_when_finished = False
        self.report: ContactExportReport | None = None
        self.destination: Path | None = None

        self.hint_label = QLabel(
            "محدوده، ستون‌ها، قالب فایل و مسیر ذخیره را مشخص کنید؛ سپس فایل خروجی ساخته می‌شود."
        )
        self.hint_label.setObjectName("ContactTransferHint")
        self.hint_label.setWordWrap(True)

        self.scope_selector = QComboBox()
        self.scope_selector.setObjectName("ContactExportScope")
        self.scope_selector.setAccessibleName("محدوده خروجی مخاطبین")
        self.scope_selector.addItem("همه مخاطبین", _SCOPE_ALL)
        if self._selected_contact_ids:
            self.scope_selector.addItem("فقط مخاطبین انتخاب‌شده", _SCOPE_SELECTED)
        self.scope_selector.addItem("نتایج فیلتر فعلی", _SCOPE_FILTERED)
        if categories:
            self.scope_selector.addItem("یک دسته‌بندی", _SCOPE_CATEGORY)

        self.category_selector = QComboBox()
        self.category_selector.setObjectName("ContactExportCategory")
        self.category_selector.setAccessibleName("دسته‌بندی برای خروجی")
        selected_category_index = -1
        for category_id, name in categories:
            self.category_selector.addItem(name, category_id)
            if category_id == current_category_id:
                selected_category_index = self.category_selector.count() - 1
        if selected_category_index >= 0:
            self.category_selector.setCurrentIndex(selected_category_index)
        self.category_selector.setEnabled(False)

        self.format_selector = QComboBox()
        self.format_selector.setObjectName("ContactExportFormat")
        for label, file_format in _FORMATS:
            self.format_selector.addItem(label, file_format)

        self.destination_input = QLineEdit()
        self.destination_input.setObjectName("ContactExportDestination")
        self.destination_input.setReadOnly(True)
        self.destination_input.setAccessibleName("مسیر ذخیره خروجی")
        self.destination_input.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.browse_button = QPushButton("انتخاب مسیر…")
        self.browse_button.setObjectName("SecondaryAction")
        wrap_button(self.browse_button)

        self.select_all_checkbox = QCheckBox("انتخاب همه ستون‌ها")
        self.select_all_checkbox.setObjectName("SelectAllContactExportFields")
        self.select_all_checkbox.setChecked(True)
        self._fields_widget = QWidget()
        self._fields_layout = QGridLayout(self._fields_widget)
        self._fields_layout.setContentsMargins(0, 0, 0, 0)
        self._fields_layout.setHorizontalSpacing(10)
        self._fields_layout.setVerticalSpacing(6)
        self.field_checks: dict[str, QCheckBox] = {}
        for field, label in CONTACT_EXPORT_FIELDS:
            check = QCheckBox(label)
            check.setChecked(True)
            check.setObjectName(f"ContactExportField_{field}")
            self.field_checks[field] = check
        self.fields_scroll = QScrollArea()
        self.fields_scroll.setWidgetResizable(True)
        self.fields_scroll.setWidget(self._fields_widget)
        self.fields_scroll.setMinimumHeight(140)
        self.status_label = QLabel("ستون‌های موردنظر را انتخاب و فایل مقصد را مشخص کنید.")
        self.status_label.setObjectName("ContactExportStatus")
        self.status_label.setWordWrap(True)

        self.export_button = QPushButton("ساخت فایل خروجی")
        self.export_button.setObjectName("PrimaryAction")
        self.cancel_button = QPushButton("بستن")
        self.cancel_button.setObjectName("CancelAction")
        wrap_button(self.export_button)
        wrap_button(self.cancel_button)
        apply_action_icon(self.browse_button, "folder")
        apply_action_icon(self.export_button, "export")

        options_card = QFrame()
        options_card.setObjectName("ContactTransferCard")
        options_layout = QVBoxLayout(options_card)
        options_layout.setContentsMargins(12, 10, 12, 10)
        options_layout.setSpacing(8)
        scope_row = FlowLayout(spacing=8)
        scope_row.addWidget(QLabel("محدوده مخاطبین:"))
        scope_row.addWidget(self.scope_selector)
        scope_row.addWidget(self.category_selector)
        options_layout.addLayout(scope_row)
        format_row = FlowLayout(spacing=8)
        format_row.addWidget(QLabel("قالب فایل:"))
        format_row.addWidget(self.format_selector)
        options_layout.addLayout(format_row)
        options_layout.addWidget(self.destination_input)
        destination_actions = FlowLayout(spacing=8)
        destination_actions.addWidget(self.browse_button)
        options_layout.addLayout(destination_actions)

        fields_card = QFrame()
        fields_card.setObjectName("ContactTransferCard")
        fields_card_layout = QVBoxLayout(fields_card)
        fields_card_layout.setContentsMargins(12, 10, 12, 10)
        fields_card_layout.setSpacing(8)
        fields_card_layout.addWidget(self.select_all_checkbox)
        fields_card_layout.addWidget(self.fields_scroll, 1)

        host = QWidget()
        host_layout = QVBoxLayout(host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.setSpacing(10)
        host_layout.addWidget(self.hint_label)
        host_layout.addWidget(options_card)
        host_layout.addWidget(fields_card, 1)

        scroll = QScrollArea()
        scroll.setObjectName("ContactTransferScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(host)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        footer = QHBoxLayout()
        footer.addWidget(self.cancel_button)
        footer.addStretch(1)
        footer.addWidget(self.export_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)
        layout.addWidget(scroll, 1)
        layout.addWidget(self.status_label)
        layout.addLayout(footer)

        self.scope_selector.currentIndexChanged.connect(self._scope_changed)
        self.select_all_checkbox.toggled.connect(self._set_all_fields)
        for check in self.field_checks.values():
            check.toggled.connect(self._sync_select_all)
        self.browse_button.clicked.connect(self._choose_destination)
        self.export_button.clicked.connect(self._start_export)
        self.cancel_button.clicked.connect(self._cancel_or_close)
        self._reflow_fields()

    def showEvent(self, event: QShowEvent) -> None:
        """Keep the export dialog and its actions above the taskbar."""
        super().showEvent(event)
        fit_dialog_to_available_screen(self, preferred_width=680, preferred_height=620)
        self._reflow_fields()

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Reflow export columns when the dialog width changes."""
        super().resizeEvent(event)
        self._reflow_fields()

    def _reflow_fields(self) -> None:
        width = max(self.width(), 1)
        columns = 1 if width < 520 else 2 if width < 760 else 3
        while self._fields_layout.count():
            item = self._fields_layout.takeAt(0)
            if item is not None:
                widget = item.widget()
                if widget is not None:
                    widget.setParent(self._fields_widget)
        for index, check in enumerate(self.field_checks.values()):
            self._fields_layout.addWidget(check, index // columns, index % columns)

    def _scope_changed(self, _index: int) -> None:
        self.category_selector.setEnabled(self.scope_selector.currentData() == _SCOPE_CATEGORY)

    def _set_all_fields(self, checked: bool) -> None:
        for check in self.field_checks.values():
            check.setChecked(checked)

    def _sync_select_all(self, _checked: bool) -> None:
        all_checked = all(check.isChecked() for check in self.field_checks.values())
        self.select_all_checkbox.blockSignals(True)
        self.select_all_checkbox.setChecked(all_checked)
        self.select_all_checkbox.blockSignals(False)

    def _choose_destination(self) -> None:
        file_format = self._selected_format()
        if file_format is None:
            return
        suffix = file_format.value
        filename, _selected_filter = QFileDialog.getSaveFileName(
            self,
            "ذخیره خروجی مخاطبین",
            f"contacts_{datetime.now().astimezone().strftime('%Y%m%d_%H%M')}.{suffix}",
            f"{suffix.upper()} (*.{suffix})",
        )
        if filename:
            self.destination_input.setText(filename)

    def _selected_format(self) -> ContactFileFormat | None:
        value = self.format_selector.currentData()
        try:
            return ContactFileFormat(value)
        except (TypeError, ValueError):
            return None

    def _start_export(self) -> None:
        if self._worker is not None:
            return
        file_format = self._selected_format()
        if file_format is None:
            return
        fields = tuple(field for field, check in self.field_checks.items() if check.isChecked())
        if not fields:
            show_warning(self, "ستون خروجی", "حداقل یک ستون را انتخاب کنید.")
            return
        path_text = self.destination_input.text().strip()
        if not path_text:
            self.status_label.setText("ابتدا مسیر ذخیره فایل خروجی را انتخاب کنید.")
            return
        destination = Path(path_text)
        if not destination.suffix:
            destination = destination.with_suffix(f".{file_format.value}")
            self.destination_input.setText(str(destination))
        if destination.suffix.casefold() != f".{file_format.value}":
            show_warning(
                self,
                "قالب فایل",
                f"پسوند مسیر باید با قالب انتخاب‌شده (.{file_format.value}) یکسان باشد.",
            )
            return
        if destination.is_dir():
            show_warning(self, "مسیر ذخیره", "مسیر انتخاب‌شده یک پوشه است.")
            return

        overwrite = destination.exists()
        if overwrite:
            if not ask_confirm(
                self,
                "تأیید جایگزینی فایل",
                f"فایل «{destination.name}» وجود دارد. جایگزین شود؟",
                kind=MessageKind.WARNING,
            ):
                return

        scope = self.scope_selector.currentData()
        query = ""
        category_id: int | None = None
        contact_ids: tuple[int, ...] | None = None
        if scope == _SCOPE_SELECTED:
            contact_ids = self._selected_contact_ids
        elif scope == _SCOPE_FILTERED:
            query = self._query
            category_id = self._current_category_id
        elif scope == _SCOPE_CATEGORY:
            selected_category = self.category_selector.currentData()
            if not isinstance(selected_category, int):
                self.status_label.setText("یک دسته‌بندی برای خروجی انتخاب کنید.")
                return
            category_id = selected_category
        elif scope != _SCOPE_ALL:
            return

        self.destination = destination
        self._cancel_event = Event()
        worker = ContactExportWorker(
            self._service,
            self._profile_id,
            destination,
            file_format,
            fields,
            query=query,
            category_id=category_id,
            contact_ids=contact_ids,
            overwrite=overwrite,
            cancelled=self._cancel_event,
        )
        self._worker = worker
        worker.signals.completed.connect(self._worker_completed)
        worker.signals.failed.connect(self._worker_failed)
        self._set_running(True)
        self.status_label.setText("در حال ساخت فایل؛ برنامه همچنان پاسخ‌گو است…")
        self._pool.start(worker)

    def _set_running(self, running: bool) -> None:
        self.scope_selector.setEnabled(not running)
        self.category_selector.setEnabled(
            not running and self.scope_selector.currentData() == _SCOPE_CATEGORY
        )
        self.format_selector.setEnabled(not running)
        self.destination_input.setEnabled(not running)
        self.browse_button.setEnabled(not running)
        self.select_all_checkbox.setEnabled(not running)
        for check in self.field_checks.values():
            check.setEnabled(not running)
        self.export_button.setEnabled(not running)
        self.cancel_button.setEnabled(True)
        self.cancel_button.setText("لغو خروجی" if running else "بستن")

    def _worker_completed(self, payload: object) -> None:
        self._worker = None
        self._set_running(False)
        if not isinstance(payload, ContactExportReport):
            self.status_label.setText("گزارش خروجی نامعتبر بود؛ فایل باز نشد.")
            if self._close_when_finished:
                self.reject()
            return
        self.report = payload
        if self._close_when_finished:
            self.accept()
            return
        self.status_label.setText(f"{payload.rows_written} مخاطب در فایل خروجی نوشته شد.")
        self.accept()

    def _worker_failed(self, message: str) -> None:
        was_cancelled = self._cancel_event.is_set()
        self._worker = None
        self._set_running(False)
        self.status_label.setText(message)
        if self._close_when_finished:
            self.reject()
        elif not was_cancelled:
            show_warning(self, "خروجی مخاطبین انجام نشد", message)

    def _cancel_or_close(self) -> None:
        if self._worker is not None:
            self._cancel_event.set()
            self.cancel_button.setEnabled(False)
            self.status_label.setText("درخواست لغو ثبت شد؛ فایل مقصد حفظ می‌شود…")
            return
        self.reject()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Wait for a running atomic export to finish or roll back its temporary file."""
        if self._worker is not None:
            self._close_when_finished = True
            self._cancel_event.set()
            self.cancel_button.setEnabled(False)
            self.status_label.setText("لغو ثبت شد؛ پس از امن‌شدن فایل پنجره بسته می‌شود.")
            event.ignore()
            return
        super().closeEvent(event)
