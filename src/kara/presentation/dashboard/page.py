"""Dashboard composition, customization, live summaries, and search."""

from __future__ import annotations

import logging
from datetime import datetime

from PySide6.QtCore import QSettings, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError

from kara.application.contacts.service import ContactService
from kara.application.notes.service import NoteService
from kara.application.preferences.service import PreferenceService
from kara.application.profiles.service import ProfileService
from kara.application.reminders.service import ReminderService
from kara.domain.preferences import DashboardLayoutPreference
from kara.domain.reminders import format_local_due
from kara.presentation.dashboard.clock import ClockPreferences
from kara.presentation.dashboard.layout import (
    DEFAULT_LAYOUT,
    DashboardLayout,
    DashboardLayoutDialog,
    DashboardLayoutStore,
)
from kara.presentation.dashboard.widgets import (
    DashboardClockWidget,
    DashboardListEntry,
    DashboardListWidget,
    DashboardSearchWidget,
    QuickActionsWidget,
    StatisticsWidget,
)
from kara.presentation.flow_layout import FlowLayout, wrap_button

_THEME_OPTIONS = (
    ("روشن", "light"),
    ("تیره", "dark"),
    ("همگام با سیستم", "system"),
)

_logger = logging.getLogger(__name__)
_SEARCH_LIMIT = 5
_LIST_LIMIT = 6


class DashboardPage(QWidget):
    """Scrollable dashboard with persistent visibility and ordering controls."""

    quick_action_requested = Signal(str)
    item_activated = Signal(str, int)
    theme_requested = Signal(str)

    def __init__(
        self,
        settings: QSettings,
        parent: QWidget | None = None,
        *,
        contact_service: ContactService | None = None,
        note_service: NoteService | None = None,
        reminder_service: ReminderService | None = None,
        active_profile_id: str | None = None,
        preference_service: PreferenceService | None = None,
        profile_service: ProfileService | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("DashboardPage")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._layout_store = DashboardLayoutStore(settings)
        self._preference_service = preference_service
        self._profile_service = profile_service
        self._contact_service = contact_service
        self._note_service = note_service
        self._reminder_service = reminder_service
        self._active_profile_id = active_profile_id
        self._dashboard_layout = self._load_layout()

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(12)

        header_host = QWidget()
        header_host.setObjectName("DashboardHeader")
        # Keep a physical left-to-right header so the RTL dashboard cannot
        # reverse the titles back onto the left edge.
        header_host.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        header = QHBoxLayout(header_host)
        header.setDirection(QHBoxLayout.Direction.LeftToRight)
        header.setContentsMargins(0, 0, 0, 0)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.greeting_label = QLabel("نمای کلی")
        self.greeting_label.setObjectName("DashboardGreeting")
        self.greeting_label.setAlignment(
            Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignVCenter
        )
        self.subtitle_label = QLabel("خلاصه وضعیت پروفایل فعال، جست‌وجو و دسترسی سریع.")
        self.subtitle_label.setObjectName("MutedText")
        self.subtitle_label.setWordWrap(False)
        self.subtitle_label.setAlignment(
            Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignRight
        )
        subtitle_width = (
            self.subtitle_label.fontMetrics().horizontalAdvance(self.subtitle_label.text()) + 8
        )
        self.subtitle_label.setMinimumWidth(subtitle_width)
        titles.addWidget(self.greeting_label)
        titles.addWidget(self.subtitle_label)
        self.refresh_button = QPushButton("به‌روزرسانی")
        self.refresh_button.setObjectName("SecondaryAction")
        self.refresh_button.setAccessibleName("به‌روزرسانی اطلاعات داشبورد")
        wrap_button(self.refresh_button)
        self.refresh_button.clicked.connect(self.refresh_statistics)
        self.layout_button = QPushButton("تنظیم چیدمان")
        self.layout_button.setObjectName("SecondaryAction")
        self.layout_button.setAccessibleName("تنظیم نمایش و ترتیب ابزارهای داشبورد")
        wrap_button(self.layout_button)
        self.layout_button.clicked.connect(self._open_layout_dialog)
        header.addWidget(self.refresh_button)
        header.addWidget(self.layout_button)
        header.addStretch(1)
        header.addLayout(titles, 0)
        outer_layout.addWidget(header_host)

        theme_row = FlowLayout(spacing=8)
        self.theme_label = QLabel("پوسته")
        self.theme_label.setObjectName("ThemeLabel")
        self.theme_selector = QComboBox()
        self.theme_selector.setObjectName("ThemeSelector")
        self.theme_selector.setAccessibleName("انتخاب پوسته")
        self.theme_selector.setMinimumWidth(150)
        for label, mode in _THEME_OPTIONS:
            self.theme_selector.addItem(label, mode)
        theme_row.addWidget(self.theme_label)
        theme_row.addWidget(self.theme_selector)
        outer_layout.addLayout(theme_row)
        self.theme_selector.currentIndexChanged.connect(self._emit_theme)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.widget_container = QWidget()
        self.widget_container.setObjectName("DashboardWidgetContainer")
        self.widget_container.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.widgets_layout = QVBoxLayout(self.widget_container)
        self.widgets_layout.setContentsMargins(0, 0, 0, 0)
        self.widgets_layout.setSpacing(16)
        self.scroll_area.setWidget(self.widget_container)
        outer_layout.addWidget(self.scroll_area, 1)

        self.search_widget = DashboardSearchWidget()
        self.search_widget.query_changed.connect(self._schedule_search)
        self.search_widget.result_activated.connect(self.item_activated.emit)
        self.search_widget.section_requested.connect(self._forward_quick_action)
        self.clock_widget = DashboardClockWidget(settings)
        self._bind_clock_preferences()
        self.statistics_widget = StatisticsWidget()
        self.statistics_widget.section_requested.connect(self._forward_quick_action)
        self.quick_actions_widget = QuickActionsWidget()
        self.quick_actions_widget.action_requested.connect(self._forward_quick_action)
        self.reminders_widget = DashboardListWidget(
            "یادآوری‌های نزدیک",
            "یادآوری فعالی برای نمایش نیست.",
            "reminders",
            "DashboardRemindersList",
        )
        self.pinned_notes_widget = DashboardListWidget(
            "یادداشت‌های سنجاق‌شده",
            "یادداشت سنجاق‌شده‌ای ندارید.",
            "notes",
            "DashboardPinnedNotesList",
        )
        self.favorites_widget = DashboardListWidget(
            "مخاطبین علاقه‌مند",
            "مخاطب علاقه‌مندی ثبت نشده است.",
            "contacts",
            "DashboardFavoritesList",
        )
        self.recent_widget = DashboardListWidget(
            "مخاطبین اخیر",
            "هنوز مخاطب اخیری باز نشده است.",
            "contacts",
            "DashboardRecentList",
        )
        for list_widget in (
            self.reminders_widget,
            self.pinned_notes_widget,
            self.favorites_widget,
            self.recent_widget,
        ):
            list_widget.item_activated.connect(self.item_activated.emit)
            list_widget.section_requested.connect(self._forward_quick_action)

        self._widgets: dict[str, QWidget] = {
            "search": self.search_widget,
            "clock": self.clock_widget,
            "statistics": self.statistics_widget,
            "quick_actions": self.quick_actions_widget,
            "reminders": self.reminders_widget,
            "pinned_notes": self.pinned_notes_widget,
            "favorites": self.favorites_widget,
            "recent": self.recent_widget,
        }
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(250)
        self._search_timer.timeout.connect(self._run_search)
        self.set_dashboard_layout(self._dashboard_layout, persist=False)
        self.refresh_statistics()

    def refresh_statistics(self) -> None:
        """Reload counts, lists, greeting, and any active dashboard search."""
        self._refresh_greeting()
        contacts = None
        notes = None
        reminders = None
        persian_numerals = self.clock_widget.current_preferences().persian_numerals
        if self._has_profile():
            try:
                if self._contact_service is not None:
                    contacts = self._contact_service.count(self._profile_id())
                if self._note_service is not None:
                    notes = self._note_service.count(self._profile_id())
                if self._reminder_service is not None:
                    reminders = self._reminder_service.count_due_today(self._profile_id())
            except (LookupError, SQLAlchemyError) as exc:
                _logger.error("Dashboard statistics failed (%s).", type(exc).__name__)
        self.statistics_widget.set_counts(
            contacts=contacts,
            notes=notes,
            reminders=reminders,
            persian_numerals=persian_numerals,
        )
        self._refresh_lists()
        if self.search_widget.search_input.text().strip():
            self._run_search()

    def focus_search(self) -> None:
        """Move keyboard focus to the dashboard global search field."""
        self.search_widget.search_input.setFocus()

    @property
    def dashboard_layout(self) -> DashboardLayout:
        """Return the currently applied layout value object."""
        return self._dashboard_layout

    def set_dashboard_layout(self, layout: DashboardLayout, *, persist: bool = True) -> None:
        """Apply a validated layout without recreating dashboard widgets."""
        validated = DashboardLayout(layout.order, layout.visible)
        while self.widgets_layout.count():
            item = self.widgets_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(self.widget_container)

        self._dashboard_layout = validated
        for key in validated.order:
            widget = self._widgets[key]
            is_visible = key in validated.visible
            widget.setVisible(is_visible)
            if is_visible:
                self.widgets_layout.addWidget(widget)
        self.widgets_layout.addStretch(1)
        if persist:
            self._save_layout(validated)

    def restore_default_layout(self) -> None:
        """Restore and persist the standard full dashboard layout."""
        self.set_dashboard_layout(DEFAULT_LAYOUT)

    def bind_profile(self, profile_id: str) -> None:
        """Reload dashboard layout and clock options for another local profile."""
        self._active_profile_id = profile_id
        self._bind_clock_preferences()
        self.set_dashboard_layout(self._load_layout(), persist=False)
        self.search_widget.search_input.clear()
        self.refresh_statistics()

    def set_theme(self, theme: str) -> None:
        """Keep the dashboard theme control aligned with the active app theme."""
        index = self.theme_selector.findData(theme)
        if index < 0:
            return
        blocked = self.theme_selector.blockSignals(True)
        self.theme_selector.setCurrentIndex(index)
        self.theme_selector.blockSignals(blocked)

    def _emit_theme(self, index: int) -> None:
        if index < 0:
            return
        value = self.theme_selector.itemData(index)
        if isinstance(value, str):
            self.theme_requested.emit(value)

    def _load_layout(self) -> DashboardLayout:
        if self._preference_service is not None and self._active_profile_id:
            stored = self._preference_service.load(self._active_profile_id).dashboard_layout
            return DashboardLayout(stored.order, stored.visible)
        return self._layout_store.load()

    def _save_layout(self, layout: DashboardLayout) -> None:
        if self._preference_service is not None and self._active_profile_id:
            self._preference_service.save_dashboard_layout(
                self._active_profile_id,
                DashboardLayoutPreference(layout.order, layout.visible),
            )
            return
        self._layout_store.save(layout)

    def _bind_clock_preferences(self) -> None:
        if self._preference_service is None or not self._active_profile_id:
            return
        profile_id = self._active_profile_id

        service = self._preference_service
        if service is None:
            return

        def load_clock() -> ClockPreferences:
            prefs = service.load(profile_id)
            return ClockPreferences(
                use_24_hour=prefs.clock_use_24_hour,
                show_seconds=prefs.clock_show_seconds,
                persian_numerals=prefs.clock_persian_numerals,
            )

        def save_clock(preferences: ClockPreferences) -> None:
            service = self._preference_service
            if service is None:
                return
            service.set_value(profile_id, "clock.use_24_hour", preferences.use_24_hour)
            service.set_value(profile_id, "clock.show_seconds", preferences.show_seconds)
            service.set_value(profile_id, "clock.persian_numerals", preferences.persian_numerals)

        timezone_id = service.load(profile_id).clock_timezone
        self.clock_widget.bind_preference_backend(load_clock, save_clock, timezone_id)

    def _open_layout_dialog(self) -> None:
        dialog = DashboardLayoutDialog(self._dashboard_layout, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.set_dashboard_layout(dialog.selected_layout())

    def _forward_quick_action(self, section: str) -> None:
        self.quick_action_requested.emit(section)

    def _schedule_search(self, _text: str) -> None:
        self._search_timer.start()

    def _run_search(self) -> None:
        query = self.search_widget.search_input.text().strip()
        if not self._has_profile() or (
            self._contact_service is None
            and self._note_service is None
            and self._reminder_service is None
        ):
            self.search_widget.set_results((), query=query, unavailable=True)
            return
        if not query:
            self.search_widget.set_results((), query="")
            return
        profile_id = self._profile_id()
        entries: list[DashboardListEntry] = []
        try:
            if self._contact_service is not None:
                for contact in self._contact_service.list_contacts(
                    profile_id, query=query, limit=_SEARCH_LIMIT
                ):
                    subtitle = contact.mobile_number or contact.organization or "مخاطب"
                    entries.append(
                        DashboardListEntry(
                            title=f"مخاطب · {contact.full_name}",
                            subtitle=subtitle,
                            section="contacts",
                            item_id=contact.id,
                        )
                    )
            if self._note_service is not None:
                for note in self._note_service.list_notes(
                    profile_id, query=query, limit=_SEARCH_LIMIT
                ):
                    entries.append(
                        DashboardListEntry(
                            title=f"یادداشت · {note.title}",
                            subtitle=note.body_plain[:80],
                            section="notes",
                            item_id=note.id,
                        )
                    )
            if self._reminder_service is not None:
                for reminder in self._reminder_service.list_reminders(
                    profile_id, query=query, limit=_SEARCH_LIMIT
                ):
                    entries.append(
                        DashboardListEntry(
                            title=f"یادآوری · {reminder.title}",
                            subtitle=format_local_due(
                                reminder.due_at_utc,
                                reminder.timezone_id,
                                persian_numerals=self.clock_widget.current_preferences().persian_numerals,
                            ),
                            section="reminders",
                            item_id=reminder.id,
                        )
                    )
        except (LookupError, SQLAlchemyError) as exc:
            _logger.error("Dashboard search failed (%s).", type(exc).__name__)
            self.search_widget.set_results((), query=query)
            self.search_widget.hint_label.setText("جست‌وجو انجام نشد. دوباره تلاش کنید.")
            return
        self.search_widget.set_results(entries, query=query)

    def _refresh_lists(self) -> None:
        unavailable = "این فهرست پس از اتصال داده‌های پروفایل نمایش داده می‌شود."
        if not self._has_profile():
            for widget in (
                self.reminders_widget,
                self.pinned_notes_widget,
                self.favorites_widget,
                self.recent_widget,
            ):
                widget.set_entries((), unavailable_text=unavailable)
            return
        profile_id = self._profile_id()
        self.reminders_widget.set_entries(self._reminder_entries(profile_id))
        self.pinned_notes_widget.set_entries(self._pinned_note_entries(profile_id))
        self.favorites_widget.set_entries(self._favorite_entries(profile_id))
        self.recent_widget.set_entries(self._recent_entries(profile_id))

    def _reminder_entries(self, profile_id: str) -> tuple[DashboardListEntry, ...]:
        if self._reminder_service is None:
            return ()
        try:
            reminders = self._reminder_service.list_reminders(
                profile_id, view="active", sort_by="due", limit=_LIST_LIMIT
            )
        except (LookupError, SQLAlchemyError) as exc:
            _logger.error("Dashboard reminder list failed (%s).", type(exc).__name__)
            return ()
        return tuple(
            DashboardListEntry(
                title=reminder.title,
                subtitle=format_local_due(
                    reminder.due_at_utc,
                    reminder.timezone_id,
                    persian_numerals=self.clock_widget.current_preferences().persian_numerals,
                ),
                section="reminders",
                item_id=reminder.id,
            )
            for reminder in reminders
        )

    def _pinned_note_entries(self, profile_id: str) -> tuple[DashboardListEntry, ...]:
        if self._note_service is None:
            return ()
        try:
            notes = self._note_service.list_notes(profile_id, pinned_only=True, limit=_LIST_LIMIT)
        except (LookupError, SQLAlchemyError) as exc:
            _logger.error("Dashboard pinned notes failed (%s).", type(exc).__name__)
            return ()
        return tuple(
            DashboardListEntry(
                title=note.title,
                subtitle=note.body_plain[:80],
                section="notes",
                item_id=note.id,
            )
            for note in notes
        )

    def _favorite_entries(self, profile_id: str) -> tuple[DashboardListEntry, ...]:
        if self._contact_service is None:
            return ()
        try:
            contacts = self._contact_service.list_contacts(
                profile_id, favorites_only=True, limit=_LIST_LIMIT
            )
        except (LookupError, SQLAlchemyError) as exc:
            _logger.error("Dashboard favorites failed (%s).", type(exc).__name__)
            return ()
        return tuple(
            DashboardListEntry(
                title=contact.full_name,
                subtitle=contact.mobile_number or contact.organization or "مخاطب علاقه‌مند",
                section="contacts",
                item_id=contact.id,
            )
            for contact in contacts
        )

    def _recent_entries(self, profile_id: str) -> tuple[DashboardListEntry, ...]:
        if self._contact_service is None:
            return ()
        try:
            contacts = self._contact_service.recent_contacts(profile_id, limit=_LIST_LIMIT)
        except (LookupError, SQLAlchemyError) as exc:
            _logger.error("Dashboard recent contacts failed (%s).", type(exc).__name__)
            return ()
        return tuple(
            DashboardListEntry(
                title=contact.full_name,
                subtitle=contact.organization or contact.mobile_number or "بازدید اخیر",
                section="contacts",
                item_id=contact.id,
            )
            for contact in contacts
        )

    def _refresh_greeting(self) -> None:
        hour = datetime.now().astimezone().hour
        if 5 <= hour < 12:
            salutation = "صبح بخیر"
        elif 12 <= hour < 17:
            salutation = "روز بخیر"
        elif 17 <= hour < 21:
            salutation = "عصر بخیر"
        else:
            salutation = "شب بخیر"
        profile_name = ""
        if self._profile_service is not None and self._active_profile_id:
            profile = self._profile_service.get_active(self._active_profile_id)
            if profile is not None:
                profile_name = profile.name
        if profile_name:
            display_name = "پیش‌فرض" if profile_name == "Default" else profile_name
            self.greeting_label.setText(f"{salutation}، {display_name}")
        else:
            self.greeting_label.setText(salutation)

    def _has_profile(self) -> bool:
        return bool(self._active_profile_id)

    def _profile_id(self) -> str:
        if not self._active_profile_id:
            raise RuntimeError("Dashboard data requires an active profile.")
        return self._active_profile_id
