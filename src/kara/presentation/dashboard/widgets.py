"""Dashboard clock, search, summaries, lists, and quick navigation actions."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from PySide6.QtCore import QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QKeyEvent, QMouseEvent, QResizeEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from kara.presentation.components import CardFrame
from kara.presentation.dashboard.clock import (
    ClockPreferences,
    DashboardClockService,
    to_persian_numerals,
)
from kara.presentation.flow_layout import FlowLayout, wrap_button

_LIST_LIMIT_HINT = 6


@dataclass(frozen=True, slots=True)
class DashboardListEntry:
    """One dashboard list row with a target section and optional record id."""

    title: str
    subtitle: str
    section: str
    item_id: int | None = None


class DashboardClockWidget(CardFrame):
    """Live, timezone-aware clock with Persian/Gregorian date and local options."""

    def __init__(self, settings: QSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._service = DashboardClockService()
        self._preference_loader: Callable[[], ClockPreferences] | None = None
        self._preference_saver: Callable[[ClockPreferences], None] | None = None
        self._timezone_id = ""
        self.setObjectName("DashboardClockCard")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

        header = QHBoxLayout()
        header.setDirection(QHBoxLayout.Direction.RightToLeft)
        heading = QLabel("ساعت و تاریخ")
        heading.setObjectName("WidgetHeading")
        heading.setAlignment(
            Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignVCenter
        )
        heading.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.timezone_label = QLabel()
        self.timezone_label.setObjectName("MutedText")
        self.timezone_label.setAlignment(
            Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignRight
        )
        header.addWidget(heading)
        header.addStretch(1)
        header.addWidget(self.timezone_label)

        self.time_label = QLabel()
        self.time_label.setObjectName("DashboardClockTime")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.weekday_label = QLabel()
        self.weekday_label.setObjectName("DashboardWeekday")
        self.weekday_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.persian_date_label = QLabel()
        self.persian_date_label.setObjectName("DashboardDate")
        self.persian_date_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.gregorian_date_label = QLabel()
        self.gregorian_date_label.setObjectName("MutedText")
        self.gregorian_date_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.hour_format_selector = QComboBox()
        self.hour_format_selector.setObjectName("ClockHourFormat")
        self.hour_format_selector.setAccessibleName("قالب نمایش ساعت")
        self.hour_format_selector.addItem("۲۴ ساعته", True)
        self.hour_format_selector.addItem("۱۲ ساعته", False)
        self.numeral_selector = QComboBox()
        self.numeral_selector.setObjectName("ClockNumerals")
        self.numeral_selector.setAccessibleName("نوع رقم‌های ساعت و تاریخ")
        self.numeral_selector.addItem("رقم فارسی", True)
        self.numeral_selector.addItem("رقم لاتین", False)
        self.seconds_checkbox = QCheckBox("نمایش ثانیه")
        self.seconds_checkbox.setObjectName("ClockSeconds")

        preferences = self._load_preferences()
        self.hour_format_selector.setCurrentIndex(
            self.hour_format_selector.findData(preferences.use_24_hour)
        )
        self.numeral_selector.setCurrentIndex(
            self.numeral_selector.findData(preferences.persian_numerals)
        )
        self.seconds_checkbox.setChecked(preferences.show_seconds)

        controls_host = QWidget()
        controls_host.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        controls = QHBoxLayout(controls_host)
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setDirection(QHBoxLayout.Direction.LeftToRight)
        controls.setSpacing(8)
        controls.addStretch(1)
        controls.addWidget(self.seconds_checkbox)
        controls.addWidget(self.numeral_selector)
        controls.addWidget(self.hour_format_selector)

        self.content_layout.addLayout(header)
        self.content_layout.addSpacing(4)
        self.content_layout.addWidget(self.time_label)
        self.content_layout.addWidget(self.weekday_label)
        self.content_layout.addWidget(self.persian_date_label)
        self.content_layout.addWidget(self.gregorian_date_label)
        self.content_layout.addSpacing(8)
        self.content_layout.addWidget(controls_host)

        self.hour_format_selector.currentIndexChanged.connect(self._save_preferences)
        self.numeral_selector.currentIndexChanged.connect(self._save_preferences)
        self.seconds_checkbox.toggled.connect(self._save_preferences)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.refresh)
        self._refresh_timezone_label()
        self.refresh()
        self._timer.start()

    def bind_preference_backend(
        self,
        loader: Callable[[], ClockPreferences],
        saver: Callable[[ClockPreferences], None],
        timezone_id: str = "",
    ) -> None:
        """Load and persist clock options through a profile preference backend."""
        self._preference_loader = loader
        self._preference_saver = saver
        self.set_timezone_id(timezone_id)
        preferences = loader()
        self.hour_format_selector.blockSignals(True)
        self.numeral_selector.blockSignals(True)
        self.seconds_checkbox.blockSignals(True)
        self.hour_format_selector.setCurrentIndex(
            self.hour_format_selector.findData(preferences.use_24_hour)
        )
        self.numeral_selector.setCurrentIndex(
            self.numeral_selector.findData(preferences.persian_numerals)
        )
        self.seconds_checkbox.setChecked(preferences.show_seconds)
        self.hour_format_selector.blockSignals(False)
        self.numeral_selector.blockSignals(False)
        self.seconds_checkbox.blockSignals(False)
        self.refresh()

    def set_timezone_id(self, timezone_id: str) -> None:
        """Apply an optional IANA display timezone, falling back to the system zone."""
        self._timezone_id = timezone_id
        display_zone = None
        if timezone_id:
            try:
                display_zone = ZoneInfo(timezone_id)
            except (ZoneInfoNotFoundError, ValueError, OSError):
                display_zone = None
        self._service = DashboardClockService(display_timezone=display_zone)
        self._refresh_timezone_label()

    def current_preferences(self) -> ClockPreferences:
        """Return the clock options currently applied by this widget."""
        return self._load_preferences()

    def refresh(self) -> None:
        """Render the current clock instant using the selected display options."""
        display = self._service.display(self._load_preferences())
        self.time_label.setText(display.time_text)
        self.weekday_label.setText(display.weekday_text)
        self.persian_date_label.setText(display.persian_date_text)
        self.gregorian_date_label.setText(display.gregorian_date_text)

    def _refresh_timezone_label(self) -> None:
        if self._timezone_id:
            self.timezone_label.setText(f"منطقه زمانی: {self._timezone_id}")
        else:
            self.timezone_label.setText("منطقه زمانی سیستم")

    def _load_preferences(self) -> ClockPreferences:
        if self._preference_loader is not None:
            return self._preference_loader()
        return ClockPreferences(
            use_24_hour=self._read_bool("dashboard/clock/use_24_hour", True),
            show_seconds=self._read_bool("dashboard/clock/show_seconds", False),
            persian_numerals=self._read_bool("dashboard/clock/persian_numerals", True),
        )

    def _read_bool(self, key: str, default: bool) -> bool:
        try:
            value = self._settings.value(key, default, type=bool)
        except (TypeError, ValueError):
            return default
        return value if isinstance(value, bool) else default

    def _save_preferences(self, *_arguments: object) -> None:
        preferences = ClockPreferences(
            use_24_hour=bool(self.hour_format_selector.currentData()),
            show_seconds=self.seconds_checkbox.isChecked(),
            persian_numerals=bool(self.numeral_selector.currentData()),
        )
        if self._preference_saver is not None:
            self._preference_saver(preferences)
        else:
            self._settings.setValue("dashboard/clock/use_24_hour", preferences.use_24_hour)
            self._settings.setValue(
                "dashboard/clock/persian_numerals", preferences.persian_numerals
            )
            self._settings.setValue("dashboard/clock/show_seconds", preferences.show_seconds)
            self._settings.sync()
        self.refresh()


class StatisticCard(CardFrame):
    """Focusable statistic card that opens the matching module."""

    clicked = Signal()

    def __init__(self, title: str, accessible_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("StatisticCard")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(accessible_name)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.value_label = QLabel("—")
        self.value_label.setObjectName("StatisticValue")
        right_align = (
            Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignVCenter
        )
        self.value_label.setAlignment(right_align)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("StatisticTitle")
        self.title_label.setAlignment(right_align)
        self.caption_label = QLabel("برای مشاهده این بخش انتخاب کنید")
        self.caption_label.setObjectName("MutedText")
        self.caption_label.setWordWrap(True)
        self.caption_label.setAlignment(right_align)
        self.content_layout.addWidget(self.value_label)
        self.content_layout.addWidget(self.title_label)
        self.content_layout.addWidget(self.caption_label)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in {Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space}:
            self.clicked.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class StatisticsWidget(QWidget):
    """Responsive live statistic cards for contacts, notes, and due reminders."""

    section_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("DashboardStatistics")
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(14)
        self.contacts_card = StatisticCard("مخاطبین", "رفتن به مخاطبین")
        self.notes_card = StatisticCard("یادداشت‌ها", "رفتن به یادداشت‌ها")
        self.reminders_card = StatisticCard("یادآوری‌های امروز", "رفتن به یادآوری‌ها")
        self.contacts_card.clicked.connect(lambda: self.section_requested.emit("contacts"))
        self.notes_card.clicked.connect(lambda: self.section_requested.emit("notes"))
        self.reminders_card.clicked.connect(lambda: self.section_requested.emit("reminders"))
        self.contacts_value = self.contacts_card.value_label
        self.notes_value = self.notes_card.value_label
        self.reminders_value = self.reminders_card.value_label
        self.contacts_caption = self.contacts_card.caption_label
        self.notes_caption = self.notes_card.caption_label
        self.reminders_caption = self.reminders_card.caption_label
        self._relayout(max(self.width(), 900))

    def set_counts(
        self,
        *,
        contacts: int | None = None,
        notes: int | None = None,
        reminders: int | None = None,
        persian_numerals: bool = False,
    ) -> None:
        """Show live counts for modules that are already implemented."""
        if contacts is not None:
            self.contacts_value.setText(_format_count(contacts, persian_numerals))
            self.contacts_caption.setText("مخاطبین فعال این پروفایل")
        if notes is not None:
            self.notes_value.setText(_format_count(notes, persian_numerals))
            self.notes_caption.setText("یادداشت‌های فعال این پروفایل")
        if reminders is not None:
            self.reminders_value.setText(_format_count(reminders, persian_numerals))
            self.reminders_caption.setText("یادآوری‌های سررسیدشده تا پایان امروز")

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._relayout(event.size().width())

    def _relayout(self, width: int) -> None:
        columns = 3 if width >= 720 else 1
        cards = (self.contacts_card, self.notes_card, self.reminders_card)
        for card in cards:
            self._grid.removeWidget(card)
        for index, card in enumerate(cards):
            row, column = divmod(index, columns)
            self._grid.addWidget(card, row, column)
            self._grid.setColumnStretch(column, 1)


class DashboardSearchWidget(CardFrame):
    """Debounced global search entry with grouped result rows."""

    query_changed = Signal(str)
    result_activated = Signal(str, int)
    section_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("DashboardSearchCard")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        heading = QLabel("جست‌وجوی سراسری")
        heading.setObjectName("WidgetHeading")
        heading.setAlignment(
            Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignVCenter
        )
        heading.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.search_input = QLineEdit()
        self.search_input.setObjectName("DashboardSearchInput")
        self.search_input.setAccessibleName("جست‌وجو در مخاطبین، یادداشت‌ها و یادآوری‌ها")
        self.search_input.setPlaceholderText("جست‌وجو در مخاطبین، یادداشت‌ها و یادآوری‌ها…")
        self.hint_label = QLabel(
            "عبارتی وارد کنید تا نتایج مخاطبین، یادداشت‌ها و یادآوری‌ها دیده شود."
        )
        self.hint_label.setObjectName("MutedText")
        self.hint_label.setWordWrap(True)
        self.results_list = QListWidget()
        self.results_list.setObjectName("DashboardSearchResults")
        self.results_list.setAccessibleName("نتایج جست‌وجوی سراسری")
        self.results_list.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.results_list.setMinimumHeight(120)
        self.results_list.hide()
        self.content_layout.addWidget(heading)
        self.content_layout.addWidget(self.search_input)
        self.content_layout.addWidget(self.hint_label)
        self.content_layout.addWidget(self.results_list)
        self.search_input.textChanged.connect(self.query_changed.emit)
        self.search_input.returnPressed.connect(self._activate_current)
        self.results_list.itemActivated.connect(self._activate_item)
        self.results_list.itemDoubleClicked.connect(self._activate_item)

    def set_results(
        self,
        entries: Sequence[DashboardListEntry],
        *,
        query: str,
        unavailable: bool = False,
    ) -> None:
        """Render search hits or an empty/unavailable message."""
        self.results_list.clear()
        if unavailable:
            self.hint_label.setText("جست‌وجو پس از اتصال داده‌های پروفایل فعال می‌شود.")
            self.results_list.hide()
            self.hint_label.show()
            return
        if not query:
            self.hint_label.setText(
                "عبارتی وارد کنید تا نتایج مخاطبین، یادداشت‌ها و یادآوری‌ها دیده شود."
            )
            self.results_list.hide()
            self.hint_label.show()
            return
        if not entries:
            self.hint_label.setText("نتیجه‌ای برای این عبارت یافت نشد.")
            self.results_list.hide()
            self.hint_label.show()
            return
        self.hint_label.hide()
        self.results_list.show()
        for entry in entries:
            item = QListWidgetItem(_entry_text(entry))
            item.setData(Qt.ItemDataRole.UserRole, entry.section)
            item.setData(Qt.ItemDataRole.UserRole + 1, entry.item_id)
            item.setTextAlignment(
                Qt.AlignmentFlag.AlignAbsolute
                | Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter
            )
            self.results_list.addItem(item)
        self.results_list.setCurrentRow(0)

    def _activate_current(self) -> None:
        item = self.results_list.currentItem()
        if item is not None:
            self._activate_item(item)

    def _activate_item(self, item: QListWidgetItem) -> None:
        section = item.data(Qt.ItemDataRole.UserRole)
        item_id = item.data(Qt.ItemDataRole.UserRole + 1)
        if isinstance(section, str) and isinstance(item_id, int):
            self.result_activated.emit(section, item_id)
        elif isinstance(section, str):
            self.section_requested.emit(section)


class DashboardListWidget(CardFrame):
    """Compact titled list with empty state and a jump to the full module."""

    item_activated = Signal(str, int)
    section_requested = Signal(str)

    def __init__(
        self,
        title: str,
        empty_text: str,
        section: str,
        list_object_name: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._section = section
        self._empty_text = empty_text
        heading_row = QHBoxLayout()
        heading_row.setDirection(QHBoxLayout.Direction.RightToLeft)
        heading = QLabel(title)
        heading.setObjectName("WidgetHeading")
        heading.setAlignment(
            Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignVCenter
        )
        self.open_button = QPushButton("مشاهده همه")
        self.open_button.setObjectName("SecondaryAction")
        self.open_button.setAccessibleName(f"مشاهده همه {title}")
        wrap_button(self.open_button)
        self.open_button.clicked.connect(lambda: self.section_requested.emit(self._section))
        heading_row.addWidget(heading)
        heading_row.addStretch(1)
        heading_row.addWidget(self.open_button)
        self.empty_label = QLabel(empty_text)
        self.empty_label.setObjectName("MutedText")
        self.empty_label.setWordWrap(True)
        self.list_widget = QListWidget()
        self.list_widget.setObjectName(list_object_name)
        self.list_widget.setAccessibleName(title)
        self.list_widget.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.list_widget.setMinimumHeight(88)
        self.list_widget.setMaximumHeight(220)
        self.list_widget.itemActivated.connect(self._activate_item)
        self.list_widget.itemDoubleClicked.connect(self._activate_item)
        self.content_layout.addLayout(heading_row)
        self.content_layout.addWidget(self.empty_label)
        self.content_layout.addWidget(self.list_widget)
        self.set_entries(())

    def set_entries(
        self,
        entries: Sequence[DashboardListEntry],
        *,
        unavailable_text: str | None = None,
    ) -> None:
        """Replace list rows or show the configured empty/unavailable message."""
        self.list_widget.clear()
        if unavailable_text is not None:
            self.empty_label.setText(unavailable_text)
            self.empty_label.show()
            self.list_widget.hide()
            return
        if not entries:
            self.empty_label.setText(self._empty_text)
            self.empty_label.show()
            self.list_widget.hide()
            return
        self.empty_label.hide()
        self.list_widget.show()
        for entry in entries[:_LIST_LIMIT_HINT]:
            item = QListWidgetItem(_entry_text(entry))
            item.setData(Qt.ItemDataRole.UserRole, entry.section)
            item.setData(Qt.ItemDataRole.UserRole + 1, entry.item_id)
            item.setTextAlignment(
                Qt.AlignmentFlag.AlignAbsolute
                | Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter
            )
            self.list_widget.addItem(item)

    def _activate_item(self, item: QListWidgetItem) -> None:
        section = item.data(Qt.ItemDataRole.UserRole)
        item_id = item.data(Qt.ItemDataRole.UserRole + 1)
        if isinstance(section, str) and isinstance(item_id, int):
            self.item_activated.emit(section, item_id)
        elif isinstance(section, str):
            self.section_requested.emit(section)


class QuickActionsWidget(CardFrame):
    """Quick create and navigation actions for the main productivity modules."""

    action_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        heading = QLabel("دسترسی سریع")
        heading.setObjectName("WidgetHeading")
        heading.setAlignment(
            Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignVCenter
        )
        hint = QLabel("ایجاد رکورد جدید یا رفتن مستقیم به بخش مربوط.")
        hint.setObjectName("MutedText")
        hint.setWordWrap(True)
        buttons = FlowLayout(spacing=8)
        self.new_contact_button = QPushButton("مخاطب جدید")
        self.new_contact_button.setObjectName("PrimaryAction")
        self.new_note_button = QPushButton("یادداشت جدید")
        self.new_note_button.setObjectName("PrimaryAction")
        self.new_reminder_button = QPushButton("یادآوری جدید")
        self.new_reminder_button.setObjectName("PrimaryAction")
        self.contacts_button = QPushButton("رفتن به مخاطبین")
        self.contacts_button.setObjectName("SecondaryAction")
        self.notes_button = QPushButton("رفتن به یادداشت‌ها")
        self.notes_button.setObjectName("SecondaryAction")
        self.reminders_button = QPushButton("رفتن به یادآوری‌ها")
        self.reminders_button.setObjectName("SecondaryAction")
        self.settings_button = QPushButton("رفتن به تنظیمات")
        self.settings_button.setObjectName("SecondaryAction")
        mapping = (
            (self.new_contact_button, "contacts.new"),
            (self.new_note_button, "notes.new"),
            (self.new_reminder_button, "reminders.new"),
            (self.contacts_button, "contacts"),
            (self.notes_button, "notes"),
            (self.reminders_button, "reminders"),
            (self.settings_button, "settings"),
        )
        for button, action in mapping:
            button.clicked.connect(
                lambda _checked=False, selected=action: self.action_requested.emit(selected)
            )
            wrap_button(button)
            buttons.addWidget(button)
        self.content_layout.addWidget(heading)
        self.content_layout.addWidget(hint)
        self.content_layout.addLayout(buttons)


def _format_count(value: int, persian_numerals: bool) -> str:
    text = str(value)
    return to_persian_numerals(text) if persian_numerals else text


def _entry_text(entry: DashboardListEntry) -> str:
    if entry.subtitle:
        return f"{entry.title}\n{entry.subtitle}"
    return entry.title
