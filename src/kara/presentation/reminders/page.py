"""Profile-scoped reminders workspace with complete, snooze, and activity."""

from __future__ import annotations

import logging
from typing import cast

from PySide6.QtCore import QSettings, Qt, QThreadPool, QTimer
from PySide6.QtGui import QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError

from kara.application.preferences.service import PreferenceService
from kara.application.reminders.service import ReminderService
from kara.domain.activity import DEFAULT_ACTIVITY_RETENTION_DAYS, validate_retention_days
from kara.domain.preferences import PreferenceSet
from kara.domain.reminders import (
    ReminderDraft,
    ReminderValidationError,
    format_local_due,
    resolve_timezone,
)
from kara.infrastructure.database.models.reminder import Reminder
from kara.presentation.action_icons import apply_action_icon, current_action_colors
from kara.presentation.design_system import ThemeTokens
from kara.presentation.flow_layout import FlowLayout, wrap_button
from kara.presentation.messages import ask_delete, ask_item, set_status, show_warning
from kara.presentation.reminders.form import ReminderFormDialog
from kara.presentation.reminders.workers import ReminderLoadWorker

_logger = logging.getLogger(__name__)
_PAGE_SIZE = 50
_SNOOZE_CHOICES = (
    ("۵ دقیقه", 5),
    ("۱۰ دقیقه", 10),
    ("۱۵ دقیقه", 15),
    ("۳۰ دقیقه", 30),
    ("۶۰ دقیقه", 60),
)
_ACTIVITY_LABELS = {
    "reminder.created": "یادآوری ایجاد شد",
    "reminder.updated": "یادآوری ویرایش شد",
    "reminder.completed": "یادآوری انجام شد",
    "reminder.snoozed": "یادآوری به تعویق افتاد",
    "reminder.deleted": "یادآوری حذف شد",
    "reminder.restored": "یادآوری بازیابی شد",
    "reminder.notified": "اعلان یادآوری ارسال شد",
}


class RemindersPage(QWidget):
    """RTL reminder manager with due actions and recent non-sensitive activity."""

    def __init__(
        self,
        service: ReminderService,
        profile_id: str,
        parent: QWidget | None = None,
        *,
        settings: QSettings | None = None,
        preferences: PreferenceSet | None = None,
        preference_service: PreferenceService | None = None,
    ) -> None:
        super().__init__(parent)
        if not profile_id:
            raise ValueError("RemindersPage requires an explicit active profile id.")
        self.setObjectName("RemindersPage")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._service = service
        self._profile_id = profile_id
        self._settings = settings
        self._preferences = preferences
        self._preference_service = preference_service
        self._confirm_destructive = True
        self._offset = 0
        self._request_id = 0
        self._reminders_by_id: dict[int, Reminder] = {}
        self._pending_select_id: int | None = None
        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(1)
        self._icon_text, self._icon_muted, self._icon_surface = current_action_colors()

        self.page_hint = QLabel("جست‌وجو، تکمیل و مدیریت یادآوری‌های این پروفایل")
        self.page_hint.setObjectName("RemindersPageHint")
        self.page_hint.setWordWrap(True)
        self.page_hint.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignVCenter
        )

        self.search_input = QLineEdit()
        self.search_input.setObjectName("ReminderSearch")
        self.search_input.setAccessibleName("جست‌وجو در یادآوری‌ها")
        self.search_input.setPlaceholderText("جست‌وجوی عنوان…")
        self.view_selector = QComboBox()
        self.view_selector.setObjectName("ReminderViewFilter")
        self.view_selector.addItem("فعال", "active")
        self.view_selector.addItem("انجام‌شده", "completed")
        self.view_selector.addItem("زباله‌دان", "trash")
        self.sort_selector = QComboBox()
        self.sort_selector.setObjectName("ReminderSort")
        self.sort_selector.addItem("سررسید", "due")
        self.sort_selector.addItem("عنوان", "title")
        self.sort_selector.addItem("آخرین تغییر", "updated")

        self.new_button = self._button("یادآوری جدید", "PrimaryAction", "ایجاد یادآوری")
        self.edit_button = self._button("ویرایش", "SecondaryAction", "ویرایش یادآوری")
        self.complete_button = self._button("انجام شد", "SecondaryAction", "تکمیل یادآوری")
        self.snooze_button = self._button("تعویق", "SecondaryAction", "تعویق یادآوری")
        self.delete_button = self._button("حذف", "DangerAction", "حذف یادآوری انتخاب‌شده")
        self.restore_button = self._button("بازیابی", "SecondaryAction", "بازیابی یادآوری")
        self.purge_button = self._button("حذف دائم", "DangerAction", "حذف دائمی یادآوری")
        self.previous_button = self._button("قبلی", "SecondaryAction", "صفحه قبل")
        self.next_button = self._button("بعدی", "SecondaryAction", "صفحه بعد")

        self.reminder_list = QListWidget()
        self.reminder_list.setObjectName("ReminderList")
        self.reminder_list.setAccessibleName("فهرست یادآوری‌ها")
        self.details_label = QLabel("یک یادآوری را انتخاب کنید.")
        self.details_label.setObjectName("MutedText")
        self.details_label.setWordWrap(True)
        self.details_label.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.timezone_warning = QLabel()
        self.timezone_warning.setObjectName("MutedText")
        self.timezone_warning.setWordWrap(True)
        self.status_label = QLabel()
        self.status_label.setObjectName("MutedText")
        self.page_label = QLabel()
        self.page_label.setObjectName("MutedText")
        self.empty_label = QLabel("هنوز یادآوری‌ای در این نما نیست.")
        self.empty_label.setObjectName("MutedText")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.activity_list = QListWidget()
        self.activity_list.setObjectName("ReminderActivityList")
        self.activity_list.setAccessibleName("فعالیت‌های اخیر یادآوری")
        self.notification_status = QLabel()
        self.notification_status.setObjectName("MutedText")
        self.notification_status.setWordWrap(True)
        self.retention_selector = QComboBox()
        self.retention_selector.setObjectName("ActivityRetention")
        self.retention_selector.setAccessibleName("مدت نگهداری فعالیت‌ها")
        for days, label in ((30, "۳۰ روز"), (90, "۹۰ روز"), (180, "۱۸۰ روز"), (365, "۳۶۵ روز")):
            self.retention_selector.addItem(label, days)
        self._apply_retention_preference()
        if preferences is not None:
            self.apply_preferences(preferences)

        self._build_layout()
        self._connect_signals()
        self.refresh_action_icons()
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(250)
        self._search_timer.timeout.connect(self.refresh)
        self.refresh()
        self.refresh_activity()

    def refresh_action_icons(self, tokens: ThemeTokens | None = None) -> None:
        """Reapply related reminder-action icons for the current theme."""
        if tokens is not None:
            self._icon_text = tokens.text
            self._icon_muted = tokens.muted
            self._icon_surface = tokens.surface
        else:
            self._icon_text, self._icon_muted, self._icon_surface = current_action_colors()
        mapping = (
            (self.new_button, "plus"),
            (self.edit_button, "edit"),
            (self.complete_button, "check"),
            (self.snooze_button, "snooze"),
            (self.delete_button, "trash"),
            (self.restore_button, "restore"),
            (self.purge_button, "trash"),
            (self.previous_button, "next"),
            (self.next_button, "prev"),
        )
        for button, icon_name in mapping:
            apply_action_icon(
                button,
                icon_name,
                text=self._icon_text,
                muted=self._icon_muted,
                surface=self._icon_surface,
            )

    def bind_profile(self, profile_id: str, preferences: PreferenceSet | None = None) -> None:
        """Switch reminders and activity history to another local profile."""
        if not profile_id:
            raise ValueError("RemindersPage requires an explicit active profile id.")
        self._profile_id = profile_id
        self._offset = 0
        if preferences is not None:
            self.apply_preferences(preferences)
        self.refresh()
        self.refresh_activity()

    def _persian_numerals(self) -> bool:
        if self._preferences is None:
            return True
        return self._preferences.clock_persian_numerals

    def _format_due(self, due_at_utc: int, timezone_id: str) -> str:
        return format_local_due(
            due_at_utc,
            timezone_id,
            persian_numerals=self._persian_numerals(),
        )

    def apply_preferences(self, preferences: PreferenceSet) -> None:
        """Apply confirmation policy and activity retention from profile settings."""
        self._preferences = preferences
        self._confirm_destructive = preferences.confirm_destructive
        self._service.set_retention_days(preferences.activity_retention_days)
        index = self.retention_selector.findData(preferences.activity_retention_days)
        if index >= 0:
            self.retention_selector.blockSignals(True)
            self.retention_selector.setCurrentIndex(index)
            self.retention_selector.blockSignals(False)

    def set_notification_status(self, text: str) -> None:
        """Show whether OS notifications are available or an in-app fallback is used."""
        self.notification_status.setText(text)

    def refresh(self) -> None:
        """Request a fresh reminder page without blocking the GUI thread."""
        self._search_timer.stop()
        self._start_load()

    def reveal_reminder(self, reminder_id: int) -> None:
        """Open the reminders list focused on one profile-owned reminder."""
        reminder = self._service.get(self._profile_id, reminder_id)
        if reminder is None:
            return
        view = "completed" if reminder.is_completed else "active"
        if reminder.deleted_at_utc is not None:
            view = "trash"
        self.view_selector.blockSignals(True)
        index = self.view_selector.findData(view)
        self.view_selector.setCurrentIndex(max(index, 0))
        self.view_selector.blockSignals(False)
        self.search_input.blockSignals(True)
        self.search_input.setText(reminder.title)
        self.search_input.blockSignals(False)
        self._offset = 0
        self._pending_select_id = reminder_id
        self.refresh()

    def refresh_activity(self) -> None:
        """Reload the recent activity list for the active profile."""
        self.activity_list.clear()
        try:
            events = self._service.list_recent_activity(self._profile_id, limit=20)
        except (LookupError, SQLAlchemyError) as exc:
            _logger.error("Activity list failed (%s).", type(exc).__name__)
            self.activity_list.addItem("بارگذاری فعالیت‌ها ناموفق بود.")
            return
        if not events:
            self.activity_list.addItem("هنوز فعالیتی ثبت نشده است.")
            return
        for event in events:
            label = _ACTIVITY_LABELS.get(event.event_type, event.event_type)
            self.activity_list.addItem(f"{label} · #{event.entity_id}")

    def shutdown(self) -> None:
        """Stop background reminder list work."""
        self._search_timer.stop()
        self._thread_pool.clear()
        self._thread_pool.waitForDone(5_000)

    def _button(self, text: str, object_name: str, accessible_name: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName(object_name)
        button.setAccessibleName(accessible_name)
        wrap_button(button)
        return button

    def _build_layout(self) -> None:
        filter_card = QFrame()
        filter_card.setObjectName("RemindersFilterBar")
        filter_layout = QVBoxLayout(filter_card)
        filter_layout.setContentsMargins(10, 8, 10, 8)
        filter_layout.setSpacing(8)
        self.search_input.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        filter_layout.addWidget(self.search_input)
        secondary_filters = FlowLayout(spacing=8)
        secondary_filters.addWidget(self.view_selector)
        secondary_filters.addWidget(self.sort_selector)
        filter_layout.addLayout(secondary_filters)

        toolbar_card = QFrame()
        toolbar_card.setObjectName("RemindersToolbar")
        toolbar_layout = QVBoxLayout(toolbar_card)
        toolbar_layout.setContentsMargins(10, 8, 10, 8)
        toolbar_layout.setSpacing(8)
        toolbar = FlowLayout(spacing=8)
        for widget in (
            self.new_button,
            self.edit_button,
            self.complete_button,
            self.snooze_button,
            self.delete_button,
            self.restore_button,
            self.purge_button,
        ):
            wrap_button(widget)
            toolbar.addWidget(widget)
        toolbar_layout.addLayout(toolbar)

        pager = QHBoxLayout()
        pager.setDirection(QHBoxLayout.Direction.RightToLeft)
        pager.addWidget(self.previous_button)
        pager.addWidget(self.page_label)
        pager.addWidget(self.next_button)
        pager.addStretch(1)
        pager.addWidget(self.status_label)

        list_panel = QFrame()
        list_panel.setObjectName("RemindersListCard")
        list_panel.setMinimumHeight(140)
        list_panel.setMinimumWidth(180)
        list_layout = QVBoxLayout(list_panel)
        list_layout.setContentsMargins(8, 8, 8, 8)
        list_layout.addWidget(self.reminder_list, 1)
        list_layout.addWidget(self.empty_label)
        list_layout.addLayout(pager)

        details_panel = QFrame()
        details_panel.setObjectName("RemindersDetailsCard")
        details_panel.setMinimumHeight(160)
        details_panel.setMinimumWidth(220)
        details_layout = QVBoxLayout(details_panel)
        details_layout.setContentsMargins(10, 8, 10, 8)
        heading = QLabel("جزئیات")
        heading.setObjectName("WidgetHeading")
        activity_heading = QLabel("فعالیت اخیر")
        activity_heading.setObjectName("WidgetHeading")
        retention_row = FlowLayout(spacing=8)
        retention_row.addWidget(QLabel("نگهداری فعالیت"))
        retention_row.addWidget(self.retention_selector)
        details_layout.addWidget(heading)
        details_layout.addWidget(self.details_label)
        details_layout.addWidget(self.timezone_warning)
        details_layout.addWidget(self.notification_status)
        details_layout.addWidget(activity_heading)
        details_layout.addLayout(retention_row)
        details_layout.addWidget(self.activity_list, 1)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setObjectName("RemindersSplitter")
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(list_panel)
        self.splitter.addWidget(details_panel)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)

        host = QWidget()
        host.setObjectName("RemindersPageHost")
        host_layout = QVBoxLayout(host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.setSpacing(8)
        host_layout.addWidget(self.page_hint)
        host_layout.addWidget(filter_card)
        host_layout.addWidget(toolbar_card)
        self.splitter.setMinimumHeight(220)
        host_layout.addWidget(self.splitter, 1)

        self._page_host = host
        self._page_scroll = QScrollArea()
        self._page_scroll.setObjectName("RemindersPageScroll")
        self._page_scroll.setWidgetResizable(True)
        self._page_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._page_scroll.setWidget(host)
        self._page_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._page_scroll)

    def showEvent(self, event: QShowEvent) -> None:
        """Fit the reminders workspace to the visible page area."""
        super().showEvent(event)
        self._fit_page_host()

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Stack the list and details on narrow windows."""
        super().resizeEvent(event)
        self._fit_page_host()

    def _fit_page_host(self) -> None:
        """Keep the reminders workspace inside the viewport on short windows."""
        self.page_hint.setVisible(self.height() >= 520)
        viewport = self._page_scroll.viewport().size()
        min_hint = self._page_host.minimumSizeHint()
        compact = viewport.height() < 540
        if compact:
            target_height = max(viewport.height(), 700)
            self._page_host.setMinimumHeight(target_height)
            self._page_host.setMaximumHeight(16777215)
        elif min_hint.height() <= viewport.height():
            target_height = viewport.height()
            self._page_host.setMinimumHeight(0)
            self._page_host.setMaximumHeight(viewport.height())
        else:
            target_height = min_hint.height()
            self._page_host.setMinimumHeight(0)
            self._page_host.setMaximumHeight(16777215)
        self._page_host.resize(viewport.width(), target_height)
        orientation = Qt.Orientation.Vertical if self.width() < 560 else Qt.Orientation.Horizontal
        if self.splitter.orientation() != orientation:
            self.splitter.setOrientation(orientation)
            if orientation is Qt.Orientation.Vertical:
                self.splitter.setSizes([max(220, self.height() // 2), max(180, self.height() // 3)])
            else:
                self.splitter.setSizes(
                    [max(240, int(self.width() * 0.58)), max(200, int(self.width() * 0.38))]
                )
        elif orientation is Qt.Orientation.Horizontal and self.width() < 760:
            self.splitter.setSizes(
                [max(240, int(self.width() * 0.58)), max(200, int(self.width() * 0.38))]
            )

    def _connect_signals(self) -> None:
        self.new_button.clicked.connect(self._create_reminder)
        self.edit_button.clicked.connect(self._edit_reminder)
        self.complete_button.clicked.connect(self._complete_reminder)
        self.snooze_button.clicked.connect(self._snooze_reminder)
        self.delete_button.clicked.connect(self._delete_reminder)
        self.restore_button.clicked.connect(self._restore_reminder)
        self.purge_button.clicked.connect(self._purge_reminder)
        self.previous_button.clicked.connect(self._previous_page)
        self.next_button.clicked.connect(self._next_page)
        self.search_input.textChanged.connect(self._schedule_search)
        self.view_selector.currentIndexChanged.connect(self._reset_and_refresh)
        self.sort_selector.currentIndexChanged.connect(self._reset_and_refresh)
        self.reminder_list.currentItemChanged.connect(self._show_selected)
        self.reminder_list.itemDoubleClicked.connect(lambda _item: self._edit_reminder())
        self.retention_selector.currentIndexChanged.connect(self._on_retention_changed)

    def _schedule_search(self, *_arguments: object) -> None:
        self._offset = 0
        self._search_timer.start()

    def _reset_and_refresh(self, *_arguments: object) -> None:
        self._offset = 0
        self.refresh()

    def _start_load(self) -> None:
        self._request_id += 1
        worker = ReminderLoadWorker(
            self._request_id,
            self._service,
            self._profile_id,
            query=self.search_input.text(),
            view=str(self.view_selector.currentData()),
            sort_by=str(self.sort_selector.currentData()),
            descending=self.sort_selector.currentData() != "due",
            offset=self._offset,
            limit=_PAGE_SIZE,
        )
        worker.signals.loaded.connect(self._on_loaded)
        worker.signals.failed.connect(self._on_failed)
        set_status(self.status_label, "در حال بارگذاری…", "info")
        self._thread_pool.start(worker)

    def _on_loaded(self, request_id: int, reminders: object) -> None:
        if request_id != self._request_id:
            return
        rows = cast(list[Reminder], reminders)
        self._reminders_by_id = {item.id: item for item in rows}
        self.reminder_list.clear()
        for reminder in rows:
            due_text = self._format_due(reminder.due_at_utc, reminder.timezone_id)
            item = QListWidgetItem(f"{reminder.title} — {due_text}")
            item.setData(Qt.ItemDataRole.UserRole, reminder.id)
            self.reminder_list.addItem(item)
        if rows:
            self.empty_label.hide()
        else:
            if self.search_input.text().strip():
                self.empty_label.setText("نتیجه‌ای برای این جست‌وجو یافت نشد.")
            else:
                self.empty_label.setText("هنوز یادآوری‌ای در این نما نیست.")
            self.empty_label.show()
        self.reminder_list.setVisible(bool(rows))
        page = (self._offset // _PAGE_SIZE) + 1
        self.page_label.setText(f"صفحه {page}")
        set_status(self.status_label, f"{len(rows)} مورد")
        self.previous_button.setEnabled(self._offset > 0)
        self.next_button.setEnabled(len(rows) == _PAGE_SIZE)
        pending_id = self._pending_select_id
        self._pending_select_id = None
        if pending_id is not None:
            self._select_reminder_id(pending_id)
        self._sync_action_state()
        self.refresh_activity()

    def _on_failed(self, request_id: int) -> None:
        if request_id != self._request_id:
            return
        self.reminder_list.clear()
        self.reminder_list.hide()
        self.empty_label.setText("بارگذاری یادآوری‌ها انجام نشد. دوباره تلاش کنید.")
        self.empty_label.show()
        set_status(self.status_label, "بارگذاری یادآوری‌ها ناموفق بود.", "error")

    def _select_reminder_id(self, reminder_id: int) -> None:
        for index in range(self.reminder_list.count()):
            item = self.reminder_list.item(index)
            if item is not None and item.data(Qt.ItemDataRole.UserRole) == reminder_id:
                self.reminder_list.setCurrentItem(item)
                return

    def _selected_id(self) -> int | None:
        item = self.reminder_list.currentItem()
        if item is None:
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        return value if isinstance(value, int) else None

    def _selected_reminder(self) -> Reminder | None:
        reminder_id = self._selected_id()
        if reminder_id is None:
            return None
        return self._reminders_by_id.get(reminder_id)

    def _show_selected(self, *_arguments: object) -> None:
        reminder = self._selected_reminder()
        if reminder is None:
            self.details_label.setText("یک یادآوری را انتخاب کنید.")
            self.timezone_warning.setText("")
            self._sync_action_state()
            return
        due_text = self._format_due(reminder.due_at_utc, reminder.timezone_id)
        snooze = ""
        if reminder.snoozed_until_utc is not None:
            snooze = "\nتعویق تا: " + self._format_due(
                reminder.snoozed_until_utc, reminder.timezone_id
            )
        description = reminder.description or "بدون توضیح"
        self.details_label.setText(
            f"{reminder.title}\nسررسید: {due_text}\nمنطقه زمانی: {reminder.timezone_id}"
            f"{snooze}\n{description}"
        )
        resolution = resolve_timezone(reminder.timezone_id)
        self.timezone_warning.setText(
            ""
            if resolution.available
            else "منطقه زمانی ذخیره‌شده در این سیستم موجود نیست؛ نمایش با UTC است."
        )
        self._sync_action_state()

    def _sync_action_state(self) -> None:
        view = str(self.view_selector.currentData())
        selected = self._selected_reminder() is not None
        active_view = view == "active"
        trash_view = view == "trash"
        self.edit_button.setEnabled(selected and not trash_view)
        self.complete_button.setEnabled(selected and active_view)
        self.snooze_button.setEnabled(selected and active_view)
        self.delete_button.setEnabled(selected and not trash_view)
        self.restore_button.setEnabled(selected and trash_view)
        self.purge_button.setEnabled(selected and trash_view)
        self.refresh_action_icons()

    def _create_reminder(self, _checked: bool = False) -> None:
        dialog = ReminderFormDialog(parent=self)
        if self._preferences is not None:
            dialog.notify_checkbox.setChecked(self._preferences.reminders_notify_default)
        if dialog.exec() != ReminderFormDialog.DialogCode.Accepted:
            return
        self._save_draft(dialog.draft(), reminder_id=None)

    def _edit_reminder(self, _checked: bool = False) -> None:
        reminder = self._selected_reminder()
        if reminder is None:
            return
        if str(self.view_selector.currentData()) == "trash":
            return
        dialog = ReminderFormDialog(reminder, parent=self)
        if dialog.exec() != ReminderFormDialog.DialogCode.Accepted:
            return
        self._save_draft(dialog.draft(), reminder_id=reminder.id)

    def _apply_retention_preference(self) -> None:
        days = DEFAULT_ACTIVITY_RETENTION_DAYS
        if self._preferences is not None:
            days = self._preferences.activity_retention_days
        elif self._settings is not None:
            stored = self._settings.value(
                "reminders/activity_retention_days", DEFAULT_ACTIVITY_RETENTION_DAYS
            )
            try:
                if isinstance(stored, bool) or not isinstance(stored, int | str):
                    raise TypeError
                days = validate_retention_days(int(stored))
            except (TypeError, ValueError):
                days = DEFAULT_ACTIVITY_RETENTION_DAYS
        self._service.set_retention_days(days)
        index = self.retention_selector.findData(days)
        self.retention_selector.setCurrentIndex(max(index, 1))

    def _on_retention_changed(self, *_arguments: object) -> None:
        days = self.retention_selector.currentData()
        if not isinstance(days, int):
            return
        self._service.set_retention_days(days)
        self._service.purge_expired_activity()
        if self._preference_service is not None:
            self._preference_service.set_value(
                self._profile_id, "reminders.activity_retention_days", days
            )
            return
        if self._preferences is not None:
            return
        if self._settings is not None:
            self._settings.setValue("reminders/activity_retention_days", days)
            self._settings.sync()
        self.refresh_activity()

    def _save_draft(self, draft: object, *, reminder_id: int | None) -> None:
        if not isinstance(draft, ReminderDraft):
            return
        try:
            saved = self._service.save_reminder(self._profile_id, draft, reminder_id=reminder_id)
        except (LookupError, ReminderValidationError, SQLAlchemyError) as exc:
            _logger.error("Reminder save failed (%s).", type(exc).__name__)
            show_warning(self, "کارا", "ذخیره یادآوری انجام نشد.")
            return
        if saved is None:
            show_warning(self, "کارا", "یادآوری انتخاب‌شده پیدا نشد.")
            return
        self.refresh()

    def _complete_reminder(self, _checked: bool = False) -> None:
        reminder_id = self._selected_id()
        if reminder_id is None:
            return
        try:
            completed = self._service.complete(self._profile_id, reminder_id)
        except (LookupError, ReminderValidationError, SQLAlchemyError) as exc:
            _logger.error("Reminder complete failed (%s).", type(exc).__name__)
            show_warning(self, "کارا", "تکمیل یادآوری انجام نشد.")
            return
        if completed is None:
            show_warning(self, "کارا", "یادآوری انتخاب‌شده پیدا نشد.")
            return
        self.refresh()

    def _snooze_reminder(self, _checked: bool = False) -> None:
        reminder_id = self._selected_id()
        if reminder_id is None:
            return
        labels = [label for label, _minutes in _SNOOZE_CHOICES]
        choice, accepted = ask_item(self, "تعویق یادآوری", "مدت تعویق", labels, 2)
        if not accepted:
            return
        minutes = next(value for label, value in _SNOOZE_CHOICES if label == choice)
        try:
            snoozed = self._service.snooze(self._profile_id, reminder_id, minutes)
        except (LookupError, ReminderValidationError, SQLAlchemyError) as exc:
            _logger.error("Reminder snooze failed (%s).", type(exc).__name__)
            show_warning(self, "کارا", "تعویق یادآوری انجام نشد.")
            return
        if snoozed is None:
            show_warning(self, "کارا", "یادآوری انتخاب‌شده پیدا نشد.")
            return
        self.refresh()

    def _confirm_action(self, title: str, text: str) -> bool:
        if not self._confirm_destructive:
            return True
        return ask_delete(self, title, text)

    def _delete_reminder(self, _checked: bool = False) -> None:
        reminder_id = self._selected_id()
        if reminder_id is None:
            return
        if not self._confirm_action(
            "حذف یادآوری",
            "این یادآوری حذف شود؟ مورد حذف‌شده به زباله‌دان می‌رود.",
        ):
            return
        try:
            deleted = self._service.soft_delete(self._profile_id, reminder_id)
        except (LookupError, SQLAlchemyError) as exc:
            _logger.error("Reminder delete failed (%s).", type(exc).__name__)
            show_warning(self, "کارا", "حذف یادآوری انجام نشد.")
            return
        if not deleted:
            show_warning(self, "کارا", "یادآوری انتخاب‌شده پیدا نشد.")
            return
        self.refresh()

    def _restore_reminder(self, _checked: bool = False) -> None:
        reminder_id = self._selected_id()
        if reminder_id is None:
            return
        try:
            restored = self._service.restore(self._profile_id, reminder_id)
        except (LookupError, SQLAlchemyError) as exc:
            _logger.error("Reminder restore failed (%s).", type(exc).__name__)
            show_warning(self, "کارا", "بازیابی یادآوری انجام نشد.")
            return
        if not restored:
            show_warning(self, "کارا", "یادآوری انتخاب‌شده پیدا نشد.")
            return
        self.refresh()

    def _purge_reminder(self, _checked: bool = False) -> None:
        reminder_id = self._selected_id()
        if reminder_id is None:
            return
        if not self._confirm_action("حذف دائم", "این یادآوری برای همیشه حذف شود؟"):
            return
        try:
            purged = self._service.permanently_delete(self._profile_id, reminder_id)
        except (LookupError, SQLAlchemyError) as exc:
            _logger.error("Reminder purge failed (%s).", type(exc).__name__)
            show_warning(self, "کارا", "حذف دائمی انجام نشد.")
            return
        if not purged:
            show_warning(self, "کارا", "یادآوری انتخاب‌شده پیدا نشد.")
            return
        self.refresh()

    def _previous_page(self, _checked: bool = False) -> None:
        self._offset = max(0, self._offset - _PAGE_SIZE)
        self.refresh()

    def _next_page(self, _checked: bool = False) -> None:
        self._offset += _PAGE_SIZE
        self.refresh()
