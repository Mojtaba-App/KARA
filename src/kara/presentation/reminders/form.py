"""Validated reminder create/edit dialog with Persian date input."""

from __future__ import annotations

from datetime import datetime

import jdatetime
from PySide6.QtCore import Qt
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from kara.domain.reminders import (
    COMMON_TIMEZONE_IDS,
    MAX_DESCRIPTION_LENGTH,
    MAX_TIMEZONE_ID_LENGTH,
    MAX_TITLE_LENGTH,
    LocalDueInput,
    RecurrenceRule,
    ReminderDraft,
    ReminderValidationError,
    parse_int_digits,
    resolve_timezone,
    system_timezone_id,
)
from kara.infrastructure.database.models.reminder import Reminder
from kara.presentation.action_icons import apply_action_icon
from kara.presentation.assistant.fields import install_field_assist, mark_skip_assistant
from kara.presentation.assistant.runtime import current_assistant_controller
from kara.presentation.flow_layout import FlowLayout
from kara.presentation.input_limits import limit_line_edit, limit_plain_text
from kara.presentation.messages import localize_button_box
from kara.presentation.rtl import apply_rtl_inputs, mark_latin_input
from kara.presentation.user_errors import persian_user_error
from kara.presentation.window_fit import fit_dialog_to_available_screen

_FREQUENCY_LABELS = (
    ("بدون تکرار", "none"),
    ("روزانه", "daily"),
    ("هفتگی", "weekly"),
    ("ماهانه", "monthly"),
)


class ReminderFormDialog(QDialog):
    """Right-to-left reminder editor that accepts only a validated domain draft."""

    def __init__(
        self,
        reminder: Reminder | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ReminderFormDialog")
        self.setWindowTitle("ویرایش یادآوری" if reminder is not None else "یادآوری جدید")
        self.setMinimumSize(420, 360)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._draft: ReminderDraft | None = None
        self._timezone_warning = QLabel()
        self._timezone_warning.setObjectName("MutedText")
        self._timezone_warning.setWordWrap(True)

        self.title_input = QLineEdit()
        self.title_input.setObjectName("ReminderTitle")
        self.title_input.setAccessibleName("عنوان یادآوری")
        limit_line_edit(self.title_input, MAX_TITLE_LENGTH)
        self.description_input = QPlainTextEdit()
        self.description_input.setObjectName("ReminderDescription")
        self.description_input.setAccessibleName("توضیح یادآوری")
        self.description_input.setMaximumHeight(90)
        limit_plain_text(self.description_input, MAX_DESCRIPTION_LENGTH)

        self.calendar_selector = QComboBox()
        self.calendar_selector.setObjectName("ReminderCalendar")
        self.calendar_selector.addItem("شمسی", "persian")
        self.calendar_selector.addItem("میلادی", "gregorian")
        self.year_input = QLineEdit()
        self.year_input.setObjectName("ReminderYear")
        self.month_input = QLineEdit()
        self.month_input.setObjectName("ReminderMonth")
        self.day_input = QLineEdit()
        self.day_input.setObjectName("ReminderDay")
        self.hour_input = QLineEdit()
        self.hour_input.setObjectName("ReminderHour")
        self.minute_input = QLineEdit()
        self.minute_input.setObjectName("ReminderMinute")
        for widget, name in (
            (self.year_input, "سال"),
            (self.month_input, "ماه"),
            (self.day_input, "روز"),
            (self.hour_input, "ساعت"),
            (self.minute_input, "دقیقه"),
        ):
            widget.setAccessibleName(name)
            widget.setMaximumWidth(72)
            mark_latin_input(widget)
            limit_line_edit(widget, 4)

        self.timezone_selector = QComboBox()
        self.timezone_selector.setObjectName("ReminderTimezone")
        self.timezone_selector.setAccessibleName("منطقه زمانی یادآوری")
        self.timezone_selector.setEditable(True)
        timezone_edit = self.timezone_selector.lineEdit()
        if timezone_edit is not None:
            mark_latin_input(timezone_edit)
            limit_line_edit(timezone_edit, MAX_TIMEZONE_ID_LENGTH)
        default_zone = system_timezone_id()
        seen: set[str] = set()
        for zone_id in (default_zone, *COMMON_TIMEZONE_IDS):
            if zone_id not in seen:
                self.timezone_selector.addItem(zone_id, zone_id)
                seen.add(zone_id)

        self.frequency_selector = QComboBox()
        self.frequency_selector.setObjectName("ReminderFrequency")
        for label, value in _FREQUENCY_LABELS:
            self.frequency_selector.addItem(label, value)
        self.interval_spin = QSpinBox()
        self.interval_spin.setObjectName("ReminderInterval")
        self.interval_spin.setRange(1, 365)
        self.interval_spin.setValue(1)
        self.notify_checkbox = QCheckBox("اعلان هنگام سررسید")
        self.notify_checkbox.setObjectName("ReminderNotify")
        self.notify_checkbox.setChecked(True)

        self.error_label = QLabel()
        self.error_label.setObjectName("MutedText")
        self.error_label.setWordWrap(True)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        localize_button_box(self.buttons)
        self.buttons.accepted.connect(self._accept_if_valid)
        self.buttons.rejected.connect(self.reject)
        self.timezone_selector.currentTextChanged.connect(self._refresh_timezone_warning)
        self.frequency_selector.currentIndexChanged.connect(self._sync_interval_enabled)

        date_row = FlowLayout(spacing=8)
        date_row.addWidget(self.calendar_selector)
        date_row.addWidget(QLabel("سال"))
        date_row.addWidget(self.year_input)
        date_row.addWidget(QLabel("ماه"))
        date_row.addWidget(self.month_input)
        date_row.addWidget(QLabel("روز"))
        date_row.addWidget(self.day_input)
        time_row = FlowLayout(spacing=8)
        time_row.addWidget(QLabel("ساعت"))
        time_row.addWidget(self.hour_input)
        time_row.addWidget(QLabel("دقیقه"))
        time_row.addWidget(self.minute_input)
        repeat_row = FlowLayout(spacing=8)
        repeat_row.addWidget(self.frequency_selector)
        repeat_row.addWidget(QLabel("فاصله"))
        repeat_row.addWidget(self.interval_spin)

        form = QFormLayout()
        form.addRow("عنوان", self.title_input)
        form.addRow("توضیح", self.description_input)
        form.addRow("تاریخ", date_row)
        form.addRow("زمان", time_row)
        form.addRow("منطقه زمانی", self.timezone_selector)
        form.addRow("تکرار", repeat_row)
        form.addRow("", self.notify_checkbox)

        host = QWidget()
        host_layout = QVBoxLayout(host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.addLayout(form)
        host_layout.addWidget(self._timezone_warning)
        host_layout.addWidget(self.error_label)
        host_layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setObjectName("ContactFormScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(host)

        save_button = self.buttons.button(QDialogButtonBox.StandardButton.Save)
        cancel_button = self.buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if isinstance(save_button, QPushButton):
            apply_action_icon(save_button, "check")
        if isinstance(cancel_button, QPushButton):
            cancel_button.setObjectName("CancelAction")

        layout = QVBoxLayout(self)
        layout.addWidget(scroll, 1)
        layout.addWidget(self.buttons)

        if reminder is None:
            self._fill_defaults()
        else:
            self._fill_from_reminder(reminder)
        self._sync_interval_enabled()
        self._refresh_timezone_warning()
        apply_rtl_inputs(self)
        for skip_widget in (
            self.year_input,
            self.month_input,
            self.day_input,
            self.hour_input,
            self.minute_input,
            self.timezone_selector,
            self.frequency_selector,
            self.interval_spin,
            self.calendar_selector,
        ):
            mark_skip_assistant(skip_widget)
        timezone_edit = self.timezone_selector.lineEdit()
        if timezone_edit is not None:
            mark_skip_assistant(timezone_edit)
        interval_edit = self.interval_spin.findChild(QLineEdit)
        if interval_edit is not None:
            mark_skip_assistant(interval_edit)
        controller = current_assistant_controller()
        if controller is not None:
            install_field_assist(self, controller, "یادآوری‌ها")
        for widget in (
            self.year_input,
            self.month_input,
            self.day_input,
            self.hour_input,
            self.minute_input,
        ):
            mark_latin_input(widget)
        timezone_edit = self.timezone_selector.lineEdit()
        if timezone_edit is not None:
            mark_latin_input(timezone_edit)

    def showEvent(self, event: QShowEvent) -> None:
        """Keep the reminder form and its save actions above the taskbar."""
        super().showEvent(event)
        fit_dialog_to_available_screen(self, preferred_width=560, preferred_height=620)

    def draft(self) -> ReminderDraft:
        """Return the validated draft after a successful accept."""
        if self._draft is None:
            raise RuntimeError("The reminder form has no accepted draft.")
        return self._draft

    def _fill_defaults(self) -> None:
        zone_id = system_timezone_id()
        local = datetime.now(resolve_timezone(zone_id).tzinfo)
        persian = jdatetime.datetime.fromgregorian(datetime=local)
        self.year_input.setText(str(persian.year))
        self.month_input.setText(str(persian.month))
        self.day_input.setText(str(persian.day))
        self.hour_input.setText(f"{local.hour:02d}")
        self.minute_input.setText(f"{local.minute:02d}")
        index = self.timezone_selector.findData(zone_id)
        if index >= 0:
            self.timezone_selector.setCurrentIndex(index)
        else:
            self.timezone_selector.setEditText(zone_id)

    def _fill_from_reminder(self, reminder: Reminder) -> None:
        self.title_input.setText(reminder.title)
        self.description_input.setPlainText(reminder.description)
        persian = jdatetime.date.fromgregorian(
            year=reminder.local_year,
            month=reminder.local_month,
            day=reminder.local_day,
        )
        self.calendar_selector.setCurrentIndex(self.calendar_selector.findData("persian"))
        self.year_input.setText(str(persian.year))
        self.month_input.setText(str(persian.month))
        self.day_input.setText(str(persian.day))
        self.hour_input.setText(f"{reminder.local_hour:02d}")
        self.minute_input.setText(f"{reminder.local_minute:02d}")
        index = self.timezone_selector.findData(reminder.timezone_id)
        if index >= 0:
            self.timezone_selector.setCurrentIndex(index)
        else:
            self.timezone_selector.setEditText(reminder.timezone_id)
        rule = RecurrenceRule.from_json(reminder.recurrence_json)
        frequency_index = self.frequency_selector.findData(rule.frequency)
        self.frequency_selector.setCurrentIndex(max(frequency_index, 0))
        self.interval_spin.setValue(rule.interval)
        self.notify_checkbox.setChecked(reminder.notify_enabled)

    def _sync_interval_enabled(self, *_arguments: object) -> None:
        repeats = self.frequency_selector.currentData() != "none"
        self.interval_spin.setEnabled(repeats)
        if not repeats:
            self.interval_spin.setValue(1)

    def _refresh_timezone_warning(self, *_arguments: object) -> None:
        zone_id = self.timezone_selector.currentText().strip()
        try:
            resolution = resolve_timezone(zone_id)
        except ReminderValidationError:
            self._timezone_warning.setText("شناسه منطقه زمانی نامعتبر است.")
            return
        if resolution.available:
            self._timezone_warning.setText("")
            return
        self._timezone_warning.setText(
            "این منطقه زمانی در سیستم در دسترس نیست؛ محاسبه با UTC انجام می‌شود."
        )

    def _accept_if_valid(self) -> None:
        try:
            self._draft = ReminderDraft(
                title=self.title_input.text(),
                description=self.description_input.toPlainText(),
                due=LocalDueInput(
                    calendar=str(self.calendar_selector.currentData()),
                    year=parse_int_digits(self.year_input.text(), "Year"),
                    month=parse_int_digits(self.month_input.text(), "Month"),
                    day=parse_int_digits(self.day_input.text(), "Day"),
                    hour=parse_int_digits(self.hour_input.text(), "Hour"),
                    minute=parse_int_digits(self.minute_input.text(), "Minute"),
                    timezone_id=self.timezone_selector.currentText(),
                ),
                recurrence=RecurrenceRule(
                    frequency=str(self.frequency_selector.currentData()),
                    interval=self.interval_spin.value(),
                ),
                notify_enabled=self.notify_checkbox.isChecked(),
            )
        except (ReminderValidationError, ValueError) as exc:
            self.error_label.setText(persian_user_error(exc))
            return
        self.accept()
