"""Main RTL application window, navigation shell, and theme preferences."""

from collections.abc import Callable
from pathlib import Path
from time import monotonic

from PySide6.QtCore import QByteArray, QEvent, QObject, QSettings, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from kara.application.assistant.service import AssistantService
from kara.application.backup.service import BackupService
from kara.application.contacts.import_export import (
    ContactExportService,
    ContactImportService,
)
from kara.application.contacts.service import ContactService
from kara.application.notes.service import NoteService
from kara.application.preferences.service import PreferenceService
from kara.application.profiles.service import ProfileService
from kara.application.reminders.service import ReminderService
from kara.application.security.service import LockService
from kara.domain.backup import BackupValidationError
from kara.domain.preferences import DEFAULT_PREFERENCES, PreferenceSet
from kara.infrastructure.assistant.http import UrllibTransport
from kara.infrastructure.assistant.secrets import MemorySecretStore
from kara.infrastructure.platform.notifications import (
    InAppNotificationAdapter,
    NotificationAdapter,
    QtTrayNotificationAdapter,
    create_default_notification_adapter,
)
from kara.infrastructure.platform.startup import (
    StartupAdapter,
    create_startup_adapter,
    default_startup_command,
)
from kara.infrastructure.platform.tray import TrayAdapter
from kara.presentation.assistant.controller import AssistantController
from kara.presentation.assistant.fields import install_field_assist, mark_skip_assistant
from kara.presentation.assistant.page import AssistantPage
from kara.presentation.assistant.runtime import set_assistant_controller
from kara.presentation.branding import apply_widget_icon, load_app_icon
from kara.presentation.components import EmptyState
from kara.presentation.contacts.page import ContactsPage
from kara.presentation.dashboard.clock import ClockPreferences
from kara.presentation.dashboard.page import DashboardPage
from kara.presentation.design_system import DisplayPreferences, ThemeManager, ThemeMode
from kara.presentation.engagement import EngagementContext, EngagementNotifier
from kara.presentation.floating_clock import FloatingClockWindow
from kara.presentation.fonts import FontManager, FontSelection
from kara.presentation.lock_dialog import prompt_unlock
from kara.presentation.messages import (
    MessageKind,
    ask_confirm,
    present_in_app_notice,
    show_info,
    show_warning,
)
from kara.presentation.mini_mode import MiniModeWindow
from kara.presentation.navigation import NAVIGATION_ITEMS, SidebarWidget
from kara.presentation.notes.page import NotesPage
from kara.presentation.quick_note import QuickNoteWindow
from kara.presentation.reminders.page import RemindersPage
from kara.presentation.reminders.scheduler import ReminderScheduler
from kara.presentation.rtl import apply_rtl_inputs, install_rtl_input_filter
from kara.presentation.settings.page import SettingsPage
from kara.presentation.tray_menu import apply_tray_menu_style

_SECTION_LABELS = {item.key: item.label for item in NAVIGATION_ITEMS}

_SECTION_CONTENT: dict[str, tuple[str, str]] = {
    "dashboard": (
        "به کارا خوش آمدید",
        "داشبورد و تقویم فارسی در فاز سوم پیاده‌سازی می‌شوند.",
    ),
    "contacts": (
        "مدیریت مخاطبین",
        "برای دسترسی به داده‌های مخاطبین، برنامه را از مسیر اصلی اجرا کنید.",
    ),
    "notes": (
        "یادداشت‌های شما",
        "برای دسترسی به یادداشت‌ها، برنامه را از مسیر اصلی اجرا کنید.",
    ),
    "reminders": (
        "یادآوری‌ها",
        "برای دسترسی به یادآوری‌ها، برنامه را از مسیر اصلی اجرا کنید.",
    ),
    "assistant": (
        "دستیار هوشمند",
        "برای گفت‌وگو با دستیار، برنامه را از مسیر اصلی اجرا کنید.",
    ),
    "settings": (
        "تنظیمات برنامه",
        "برای دسترسی به مرکز شخصی‌سازی، برنامه را از مسیر اصلی اجرا کنید.",
    ),
}


class MainWindow(QMainWindow):
    """Responsive RTL shell with working navigation and persisted theme choice."""

    def __init__(
        self,
        settings: QSettings | None = None,
        contact_service: ContactService | None = None,
        active_profile_id: str | None = None,
        contact_import_service: ContactImportService | None = None,
        contact_export_service: ContactExportService | None = None,
        note_service: NoteService | None = None,
        reminder_service: ReminderService | None = None,
        notification_adapter: NotificationAdapter | None = None,
        preference_service: PreferenceService | None = None,
        profile_service: ProfileService | None = None,
        tray_adapter: TrayAdapter | None = None,
        startup_adapter: StartupAdapter | None = None,
        backup_service: BackupService | None = None,
        lock_service: LockService | None = None,
        assistant_service: AssistantService | None = None,
        dispose_database: Callable[[], None] | None = None,
        reopen_database: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        if contact_service is not None and active_profile_id is None:
            raise ValueError("Contact service and active profile id must be provided together.")
        if note_service is not None and active_profile_id is None:
            raise ValueError("Note service requires an active profile id.")
        if reminder_service is not None and active_profile_id is None:
            raise ValueError("Reminder service requires an active profile id.")
        if (
            active_profile_id is not None
            and contact_service is None
            and note_service is None
            and reminder_service is None
        ):
            raise ValueError("An active profile requires a contact, note, or reminder service.")
        if contact_service is None and (
            contact_import_service is not None or contact_export_service is not None
        ):
            raise ValueError("Contact transfer services require a contact service and profile.")
        application = QApplication.instance()
        if not isinstance(application, QApplication):
            raise RuntimeError("MainWindow requires a running QApplication.")

        self._settings = settings if settings is not None else QSettings()
        self._preference_service = preference_service
        self._profile_service = profile_service
        self._contact_service = contact_service
        self._note_service = note_service
        self._reminder_service = reminder_service
        self._backup_service = backup_service
        self._lock_service = lock_service
        self._dispose_database = dispose_database
        self._reopen_database = reopen_database
        self._restart_requested = False
        self._locking = False
        self._ui_locked = False
        self._lock_hidden_windows: tuple[bool, bool, bool] = (False, False, False)
        self._active_profile_id = active_profile_id
        self._shortcuts: list[QShortcut] = []
        self._force_quit = False
        self._tray_adapter = tray_adapter or TrayAdapter(self, icon=load_app_icon())
        self._startup_adapter = startup_adapter or create_startup_adapter()
        self._mini_mode: MiniModeWindow | None = None
        self._quick_note: QuickNoteWindow | None = None
        self._floating_clock: FloatingClockWindow | None = None
        apply_widget_icon(self)
        self.font_selection: FontSelection = FontManager().load()
        self._preferences = self._load_preferences()
        FontManager.apply(application, self.font_selection, self._preferences.font_size)
        install_rtl_input_filter(application)
        self.theme_manager = ThemeManager(application, self.font_selection.family)
        self.theme_manager.apply(self._preferences.theme)
        self.theme_manager.apply_display(self._display_preferences())

        self.setWindowTitle("کارا")
        self.setMinimumSize(900, 600)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

        self.sidebar = SidebarWidget()
        self.sidebar.set_sidebar_width(self._preferences.sidebar_width)
        self.dashboard_page = DashboardPage(
            self._settings,
            contact_service=contact_service,
            note_service=note_service,
            reminder_service=reminder_service,
            active_profile_id=active_profile_id,
            preference_service=preference_service,
            profile_service=profile_service,
        )
        self.contacts_page = (
            ContactsPage(
                contact_service,
                active_profile_id,
                import_service=contact_import_service,
                export_service=contact_export_service,
                preferences=self._preferences,
            )
            if contact_service is not None and active_profile_id is not None
            else None
        )
        self.notes_page = (
            NotesPage(note_service, active_profile_id, preferences=self._preferences)
            if note_service is not None and active_profile_id is not None
            else None
        )
        self.reminders_page = (
            RemindersPage(
                reminder_service,
                active_profile_id,
                settings=self._settings,
                preferences=self._preferences,
                preference_service=preference_service,
            )
            if reminder_service is not None and active_profile_id is not None
            else None
        )
        self._assistant_service = assistant_service
        if (
            self._assistant_service is None
            and preference_service is not None
            and active_profile_id is not None
        ):
            self._assistant_service = AssistantService(
                preference_service,
                MemorySecretStore(),
                UrllibTransport(),
                allow_local_http=True,
            )
        self.assistant_controller: AssistantController | None = None
        self.assistant_page: AssistantPage | None = None
        if self._assistant_service is not None and active_profile_id is not None:
            self.assistant_controller = AssistantController(
                self._assistant_service,
                active_profile_id,
                self,
            )
            set_assistant_controller(self.assistant_controller)
            self.assistant_page = AssistantPage(self.assistant_controller)
            self.assistant_controller.set_context_provider(self._assistant_app_context)
        self.settings_page = (
            SettingsPage(
                preference_service,
                profile_service,
                active_profile_id,
                backup_service=backup_service,
                lock_service=lock_service,
                assistant_service=self._assistant_service,
            )
            if preference_service is not None
            and profile_service is not None
            and active_profile_id is not None
            else None
        )
        if self.settings_page is not None:
            self.settings_page.preferences_changed.connect(self._on_preferences_changed)
            self.settings_page.profile_changed.connect(self.switch_profile)
            self.settings_page.restore_requested.connect(self._restore_from_backup)
            self.settings_page.lock_requested.connect(self.lock_application)
        self._start_tray()
        self._notification_adapter_override = notification_adapter
        self.reminder_scheduler: ReminderScheduler | None = None
        if self.reminders_page is not None and reminder_service is not None:
            adapter = notification_adapter or self._notification_adapter()
            capability = adapter.capability()
            if capability.supported and capability.channel == "qt_tray":
                status = "اعلان سیستم در دسترس است."
            elif capability.supported:
                status = "اعلان سیستم در دسترس نیست؛ از اعلان داخل برنامه استفاده می‌شود."
            else:
                status = capability.reason or "اعلان سیستم در این سکو پشتیبانی نمی‌شود."
            self.reminders_page.set_notification_status(status)
            self.reminder_scheduler = ReminderScheduler(
                reminder_service,
                active_profile_id or "",
                adapter,
                self,
            )
            self.reminder_scheduler.due_state_changed.connect(self._on_reminder_due_state_changed)
            self.reminder_scheduler.start()
        self.engagement_notifier: EngagementNotifier | None = None
        if self._active_profile_id:
            self.engagement_notifier = EngagementNotifier(
                self._engagement_adapter(),
                self._engagement_context,
                self,
            )
            self._apply_engagement_preferences()
            self.engagement_notifier.start()
        self.section_title = QLabel()
        self.section_title.setObjectName("SectionTitle")
        self.section_title.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.section_title.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignVCenter
        )
        self.theme_selector = self.dashboard_page.theme_selector
        self.dashboard_page.set_theme(self._preferences.theme)
        self.sidebar.set_animations_enabled(self._preferences.animations)
        self.page_stack = QStackedWidget()
        self.page_stack.setObjectName("PageStack")
        self.page_stack.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._page_indexes: dict[str, int] = {}

        self._build_layout()
        apply_rtl_inputs(self)
        self.sidebar.section_selected.connect(self._select_section)
        self.sidebar.exit_requested.connect(self._confirm_exit)
        self.sidebar.assistant_requested.connect(self._open_assistant)
        self.dashboard_page.quick_action_requested.connect(self._on_dashboard_action)
        self.dashboard_page.item_activated.connect(self._open_dashboard_item)
        self.dashboard_page.theme_requested.connect(self._on_theme_requested)
        self.theme_manager.theme_changed.connect(self._refresh_sidebar_icons)
        self.sidebar.set_active_section("dashboard")
        self._select_section("dashboard")
        self._refresh_sidebar_icons()
        self._install_shortcuts()
        self._apply_shell_preferences()
        self._backup_timer = QTimer(self)
        self._backup_timer.setInterval(60_000)
        self._backup_timer.timeout.connect(self._run_scheduled_backup)
        self._backup_timer.start()
        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(30_000)
        self._idle_timer.timeout.connect(self._maybe_idle_lock)
        self._last_activity = monotonic()
        self._idle_timer.start()
        application.installEventFilter(self)

        geometry = self._settings.value("window/geometry")
        if isinstance(geometry, QByteArray) and not geometry.isEmpty():
            self.restoreGeometry(geometry)
        else:
            self.resize(1180, 760)

    @property
    def current_section(self) -> str:
        """Return the active navigation section key."""
        return self.sidebar.current_section

    def page_index(self, section: str) -> int:
        """Return the stack index for a known section."""
        return self._page_indexes[section]

    def closeEvent(self, event: QCloseEvent) -> None:
        """Hide to the tray when configured; otherwise shut down cleanly."""
        self._settings.setValue("window/geometry", self.saveGeometry())
        self._settings.sync()
        if (
            not self._force_quit
            and self._preferences.close_to_tray
            and self._tray_adapter.tray_icon() is not None
        ):
            event.ignore()
            self.hide()
            return
        if self.contacts_page is not None:
            self.contacts_page.shutdown()
        if self.notes_page is not None:
            self.notes_page.shutdown()
        if self.reminder_scheduler is not None:
            self.reminder_scheduler.stop()
        if self.engagement_notifier is not None:
            self.engagement_notifier.stop()
        if self.assistant_controller is not None:
            self.assistant_controller.shutdown()
            set_assistant_controller(None)
        if self.reminders_page is not None:
            self.reminders_page.shutdown()
        self._shutdown_shell_windows()
        self._backup_timer.stop()
        self._idle_timer.stop()
        self._tray_adapter.stop()
        super().closeEvent(event)

    def changeEvent(self, event: QEvent) -> None:
        """Send a minimized window to the tray when that preference is enabled."""
        super().changeEvent(event)
        if (
            event.type() == QEvent.Type.WindowStateChange
            and self.isMinimized()
            and self._preferences.minimize_to_tray
            and self._tray_adapter.tray_icon() is not None
        ):
            self.hide()

    def _build_layout(self) -> None:
        root = QWidget()
        root.setObjectName("AppRoot")
        # Keep the shell left-to-right so the sidebar can sit on the physical
        # right edge. Child panes remain right-to-left for Persian content.
        root.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        root_layout = QHBoxLayout(root)
        root_layout.setDirection(QBoxLayout.Direction.LeftToRight)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        content = QWidget()
        content.setObjectName("ContentArea")
        content.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(28, 24, 28, 24)
        content_layout.setSpacing(22)

        header_host = QWidget()
        header_host.setObjectName("SectionHeader")
        # Keep a physical left-to-right header so the RTL content pane cannot
        # reverse the title back onto the left edge.
        header_host.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        header = QHBoxLayout(header_host)
        header.setDirection(QBoxLayout.Direction.LeftToRight)
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(12)
        header.addStretch(1)
        header.addWidget(
            self.section_title,
            0,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )
        content_layout.addWidget(header_host)

        for section, (title, description) in _SECTION_CONTENT.items():
            if section == "dashboard":
                page: QWidget = self.dashboard_page
            elif section == "contacts" and self.contacts_page is not None:
                page = self.contacts_page
            elif section == "notes" and self.notes_page is not None:
                page = self.notes_page
            elif section == "reminders" and self.reminders_page is not None:
                page = self.reminders_page
            elif section == "assistant" and self.assistant_page is not None:
                page = self.assistant_page
            elif section == "settings" and self.settings_page is not None:
                page = self.settings_page
            else:
                page = EmptyState(title, description)
            self._page_indexes[section] = self.page_stack.addWidget(page)
        content_layout.addWidget(self.page_stack, 1)
        if self.assistant_page is not None:
            self.assistant_page.section_requested.connect(self._on_assistant_section_requested)
        self._install_assistant_fields()

        root_layout.addWidget(content, 1)
        root_layout.addWidget(self.sidebar)
        self.setCentralWidget(root)

    def _stored_theme_mode(self) -> ThemeMode:
        stored_value = self._settings.value("appearance/theme", ThemeMode.SYSTEM.value)
        if not isinstance(stored_value, str):
            return ThemeMode.SYSTEM
        try:
            return ThemeMode(stored_value)
        except ValueError:
            return ThemeMode.SYSTEM

    def _on_theme_requested(self, theme: str) -> None:
        try:
            mode = ThemeMode(theme)
        except (TypeError, ValueError):
            return

        self.theme_manager.apply(mode)
        if self._preference_service is not None and self._active_profile_id:
            self._preference_service.set_value(
                self._active_profile_id, "appearance.theme", mode.value
            )
            self._preferences = self._preference_service.load(self._active_profile_id)
        else:
            self._settings.setValue("appearance/theme", mode.value)
            self._settings.sync()
        self.dashboard_page.set_theme(mode.value)

    def _select_section(self, section: str) -> None:
        if (
            self.current_section == "settings"
            and section != "settings"
            and self.settings_page is not None
            and self.settings_page.has_unsaved_changes()
        ):
            if not ask_confirm(
                self,
                "تغییرات ذخیره‌نشده",
                "تغییرات تنظیمات ذخیره نشده است. بدون ذخیره از این صفحه خارج می‌شوید؟",
                accept_text="خروج از تنظیمات",
                reject_text="ماندن",
                kind=MessageKind.WARNING,
            ):
                self.sidebar.set_active_section("settings")
                return
            self.settings_page.reload()
        index = self._page_indexes[section]
        self.sidebar.set_active_section(section)
        self.page_stack.setCurrentIndex(index)
        self.section_title.setText(_SECTION_LABELS[section])
        if section == "dashboard":
            self.dashboard_page.refresh_statistics()
        if section == "reminders" and self.reminders_page is not None:
            self.reminders_page.refresh()
        if section == "assistant" and self.assistant_page is not None:
            self.assistant_page.refresh_status()

    def _open_assistant(self) -> None:
        self._select_section("assistant")
        if self.assistant_page is not None:
            self.assistant_page.input.setFocus()

    def _assistant_app_context(self) -> str:
        lines = [f"بخش فعال: {_SECTION_LABELS.get(self.current_section, self.current_section)}"]
        profile_id = self._active_profile_id
        if profile_id:
            if self._contact_service is not None:
                lines.append(f"تعداد مخاطب فعال: {self._contact_service.count(profile_id)}")
            if self._note_service is not None:
                lines.append(f"تعداد یادداشت فعال: {self._note_service.count(profile_id)}")
            if self._reminder_service is not None:
                lines.append(f"تعداد یادآوری فعال: {self._reminder_service.count(profile_id)}")
        lines.append("بخش‌های برنامه: داشبورد، مخاطبین، یادداشت‌ها، یادآوری‌ها، دستیار، تنظیمات.")
        return "\n".join(lines)

    def _on_assistant_section_requested(self, section: str) -> None:
        if section == "settings" and self.settings_page is not None:
            self._select_section("settings")
            for index in range(self.settings_page.section_list.count()):
                item = self.settings_page.section_list.item(index)
                if item is not None and item.data(Qt.ItemDataRole.UserRole) == "assistant":
                    self.settings_page.section_list.setCurrentRow(index)
                    break
            return
        self._select_section(section)

    def _install_assistant_fields(self) -> None:
        if self.assistant_controller is None:
            return
        prefs = self.assistant_controller.service.snapshot(self.assistant_controller.profile_id)
        if not prefs.assistant_field_assist:
            return
        if self.contacts_page is not None:
            mark_skip_assistant(self.contacts_page.search_input)
            install_field_assist(self.contacts_page, self.assistant_controller, "مخاطبین")
        if self.notes_page is not None:
            mark_skip_assistant(self.notes_page.search_input)
            install_field_assist(self.notes_page, self.assistant_controller, "یادداشت‌ها")
        if self.reminders_page is not None:
            mark_skip_assistant(self.reminders_page.search_input)
            install_field_assist(self.reminders_page, self.assistant_controller, "یادآوری‌ها")
        if hasattr(self.dashboard_page, "search_widget"):
            mark_skip_assistant(self.dashboard_page.search_widget.search_input)
        if self.assistant_page is not None:
            mark_skip_assistant(self.assistant_page.input)

    def _present_in_app_reminder(self, title: str, body: str) -> None:
        present_in_app_notice(self, title, body)

    def _on_reminder_due_state_changed(self) -> None:
        if self.reminders_page is not None:
            self.reminders_page.refresh()
        self.dashboard_page.refresh_statistics()
        if self._mini_mode is not None:
            self._mini_mode.set_summary(self._mini_mode_summary())

    def switch_profile(self, profile_id: str) -> None:
        """Switch pages, scheduler, and preferences to another local profile."""
        if self._profile_service is None or self._profile_service.get_active(profile_id) is None:
            return
        self._active_profile_id = profile_id
        self._profile_service.touch(profile_id)
        self._settings.setValue("profiles/active_id", profile_id)
        self._settings.sync()
        self._preferences = self._load_preferences()
        if self.contacts_page is not None:
            self.contacts_page.bind_profile(profile_id, self._preferences)
        if self.notes_page is not None:
            self.notes_page.bind_profile(profile_id, self._preferences)
        if self.reminders_page is not None:
            self.reminders_page.bind_profile(profile_id, self._preferences)
        if self.reminder_scheduler is not None:
            self.reminder_scheduler.set_profile_id(profile_id)
        self.dashboard_page.bind_profile(profile_id)
        if self.settings_page is not None:
            self.settings_page.bind_profile(profile_id)
        if self.assistant_controller is not None:
            self.assistant_controller.bind_profile(profile_id)
        if self.assistant_page is not None:
            self.assistant_page.refresh_status()
        self._apply_preferences()
        self.dashboard_page.refresh_statistics()

    def _load_preferences(self) -> PreferenceSet:
        if self._preference_service is not None and self._active_profile_id:
            return self._preference_service.load(self._active_profile_id)
        mapping = DEFAULT_PREFERENCES.to_mapping()
        mapping["appearance.theme"] = self._stored_theme_mode().value
        from kara.domain.preferences import preference_set_from_mapping

        return preference_set_from_mapping(mapping)

    def _display_preferences(self) -> DisplayPreferences:
        return DisplayPreferences(
            accent=self._preferences.accent,
            background=self._preferences.background,
            font_size=self._preferences.font_size,
            density=self._preferences.density,
            radius=self._preferences.radius,
            animations=self._preferences.animations,
        )

    def _apply_preferences(self) -> None:
        application = QApplication.instance()
        if isinstance(application, QApplication):
            FontManager.apply(application, self.font_selection, self._preferences.font_size)
        self.theme_manager.apply(self._preferences.theme)
        self.theme_manager.apply_display(self._display_preferences())
        self.sidebar.set_sidebar_width(self._preferences.sidebar_width)
        self.dashboard_page.set_theme(self._preferences.theme)
        self.sidebar.set_animations_enabled(self._preferences.animations)
        if self.contacts_page is not None:
            self.contacts_page.apply_preferences(self._preferences)
        if self.notes_page is not None:
            self.notes_page.apply_preferences(self._preferences)
        if self.reminders_page is not None:
            self.reminders_page.apply_preferences(self._preferences)
        self._refresh_sidebar_icons()
        self._install_shortcuts()
        self._apply_shell_preferences()
        self._apply_open_shell_preferences()
        self._apply_engagement_preferences()
        self._install_assistant_fields()
        if self.assistant_page is not None:
            self.assistant_page.refresh_status()

    def _on_preferences_changed(self) -> None:
        self._preferences = self._load_preferences()
        self._apply_preferences()
        if self._active_profile_id:
            self.dashboard_page.bind_profile(self._active_profile_id)

    def _notification_adapter(self) -> NotificationAdapter:
        if self._preferences.prefer_in_app_notifications:
            return InAppNotificationAdapter(self._present_in_app_reminder)
        return create_default_notification_adapter(
            self,
            self._present_in_app_reminder,
            self._tray_adapter.tray_icon(),
        )

    def _engagement_adapter(self) -> NotificationAdapter | None:
        if self._notification_adapter_override is not None:
            return self._notification_adapter_override
        if self._preferences.prefer_in_app_notifications:
            return None
        adapter = QtTrayNotificationAdapter(self, self._tray_adapter.tray_icon())
        if adapter.capability().supported:
            return adapter
        return None

    def _engagement_context(self) -> EngagementContext:
        notes_unsaved = False
        if self.notes_page is not None:
            notes_unsaved = self.notes_page.has_unsaved_changes()
        if self._quick_note is not None and self._quick_note.has_unsaved_text():
            notes_unsaved = True
        lock_enabled = self._lock_service is not None and self._lock_service.is_enabled()
        incomplete_reminders = 0
        if self._reminder_service is not None and self._active_profile_id:
            incomplete_reminders = self._reminder_service.count(self._active_profile_id)
        return EngagementContext(
            notes_unsaved=notes_unsaved,
            lock_enabled=lock_enabled,
            incomplete_reminders=incomplete_reminders,
        )

    def _apply_engagement_preferences(self) -> None:
        if self.engagement_notifier is None:
            return
        self.engagement_notifier.set_adapter(self._engagement_adapter())
        self.engagement_notifier.apply_settings(
            enabled=self._preferences.engagement_notifications_enabled,
            per_hour=self._preferences.engagement_notifications_per_hour,
        )
        self.engagement_notifier.set_paused(self._ui_locked)

    def _install_shortcuts(self) -> None:
        for shortcut in self._shortcuts:
            shortcut.setParent(None)
            shortcut.deleteLater()
        self._shortcuts = []
        bindings = self._preferences.shortcuts
        mapping = {
            "nav.dashboard": lambda: self._select_section("dashboard"),
            "nav.contacts": lambda: self._select_section("contacts"),
            "nav.notes": lambda: self._select_section("notes"),
            "nav.reminders": lambda: self._select_section("reminders"),
            "nav.assistant": lambda: self._select_section("assistant"),
            "nav.settings": lambda: self._select_section("settings"),
            "search.focus": self._focus_search,
            "item.new": self._create_current_item,
            "notes.save": self._save_current_note,
            "shell.mini_mode": self.show_mini_mode,
            "shell.quick_note": self.show_quick_note,
            "shell.floating_clock": self.show_floating_clock,
        }
        for action, handler in mapping.items():
            sequence = bindings.get(action)
            if not sequence:
                continue
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.setContext(
                Qt.ShortcutContext.ApplicationShortcut
                if action.startswith("shell.")
                else Qt.ShortcutContext.WindowShortcut
            )
            shortcut.activated.connect(handler)
            self._shortcuts.append(shortcut)

    def _focus_search(self) -> None:
        if self.current_section == "dashboard":
            self.dashboard_page.focus_search()
            return
        widget: QLineEdit | None = None
        if self.current_section == "contacts" and self.contacts_page is not None:
            widget = self.contacts_page.search_input
        elif self.current_section == "notes" and self.notes_page is not None:
            widget = self.notes_page.search_input
        elif self.current_section == "reminders" and self.reminders_page is not None:
            widget = self.reminders_page.search_input
        elif self.current_section == "settings" and self.settings_page is not None:
            widget = self.settings_page.search_input
        if widget is not None:
            widget.setFocus()

    def _on_dashboard_action(self, action: str) -> None:
        if action.endswith(".new"):
            section = action.removesuffix(".new")
            self._select_section(section)
            self._create_current_item()
            return
        self._select_section(action)

    def _open_dashboard_item(self, section: str, item_id: int) -> None:
        self._select_section(section)
        if section == "contacts" and self.contacts_page is not None:
            self.contacts_page.reveal_contact(item_id)
        elif section == "notes" and self.notes_page is not None:
            self.notes_page.reveal_note(item_id)
        elif section == "reminders" and self.reminders_page is not None:
            self.reminders_page.reveal_reminder(item_id)

    def _create_current_item(self) -> None:
        if self.current_section == "contacts" and self.contacts_page is not None:
            self.contacts_page.add_button.click()
        elif self.current_section == "notes" and self.notes_page is not None:
            self.notes_page.new_button.click()
        elif self.current_section == "reminders" and self.reminders_page is not None:
            self.reminders_page.new_button.click()

    def _save_current_note(self) -> None:
        if self.notes_page is not None and self.current_section == "notes":
            self.notes_page._save_now()

    def show_main_window(self) -> None:
        """Restore the main window from tray or mini mode."""
        if self._ui_locked:
            return
        if self._mini_mode is not None:
            self._mini_mode.hide()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def show_mini_mode(self) -> None:
        """Open the compact mini-mode window and hide the main shell."""
        if self._ui_locked:
            return
        if self._mini_mode is None:
            self._mini_mode = MiniModeWindow(
                self._settings,
                preferences=self._clock_preferences(),
            )
            self._mini_mode.restore_requested.connect(self.show_main_window)
            self._mini_mode.quick_note_requested.connect(self.show_quick_note)
            self._mini_mode.floating_clock_requested.connect(self.show_floating_clock)
        self._mini_mode.set_preferences(self._clock_preferences())
        self._mini_mode.set_summary(self._mini_mode_summary())
        self._mini_mode.show()
        self.hide()

    def show_quick_note(self) -> None:
        """Open the quick-note composer."""
        if self._ui_locked:
            return
        if self._quick_note is None:
            self._quick_note = QuickNoteWindow(
                self._settings,
                note_service=self._note_service,
                profile_id=self._active_profile_id,
            )
            self._quick_note.saved.connect(self._on_quick_note_saved)
        self._quick_note.bind_profile(self._active_profile_id)
        self._quick_note.show()
        self._quick_note.raise_()

    def show_floating_clock(self) -> None:
        """Open the floating clock with the current display preferences."""
        if self._ui_locked:
            return
        opacity = self._preferences.floating_clock_opacity / 100
        if self._floating_clock is None:
            self._floating_clock = FloatingClockWindow(
                self._settings,
                preferences=self._clock_preferences(),
                always_on_top=self._preferences.floating_clock_always_on_top,
                opacity=opacity,
            )
        else:
            self._floating_clock.apply_window_options(
                always_on_top=self._preferences.floating_clock_always_on_top,
                opacity=opacity,
            )
            self._floating_clock.set_preferences(self._clock_preferences())
        self._floating_clock.show()
        self._floating_clock.raise_()

    def quit_application(self) -> None:
        """Exit fully even when close-to-tray is enabled."""
        self._force_quit = True
        self.close()
        application = QApplication.instance()
        if isinstance(application, QApplication):
            application.quit()

    def _confirm_exit(self) -> None:
        """Ask before leaving the application from the sidebar exit action."""
        if not ask_confirm(
            self,
            "خروج از برنامه",
            "از کارا خارج می‌شوید؟ کارهای ذخیره‌نشده ممکن است از دست بروند.",
            accept_text="خروج",
            reject_text="انصراف",
            kind=MessageKind.WARNING,
        ):
            return
        self.quit_application()

    def _clock_preferences(self) -> ClockPreferences:
        return ClockPreferences(
            use_24_hour=self._preferences.clock_use_24_hour,
            show_seconds=self._preferences.clock_show_seconds,
            persian_numerals=self._preferences.clock_persian_numerals,
        )

    def _mini_mode_summary(self) -> str:
        if self._reminder_service is None or not self._active_profile_id:
            return "حالت کوچک کارا"
        due = self._reminder_service.count_due_today(self._active_profile_id)
        count = str(due)
        if self._preferences.clock_persian_numerals:
            count = count.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
        return f"{count} یادآوری تا پایان امروز"

    def _on_quick_note_saved(self) -> None:
        if self.notes_page is not None:
            self.notes_page.refresh()
        self.dashboard_page.refresh_statistics()

    def _apply_open_shell_preferences(self) -> None:
        clock = self._clock_preferences()
        if self._mini_mode is not None:
            self._mini_mode.set_preferences(clock)
            self._mini_mode.set_summary(self._mini_mode_summary())
        if self._floating_clock is not None:
            self._floating_clock.apply_window_options(
                always_on_top=self._preferences.floating_clock_always_on_top,
                opacity=self._preferences.floating_clock_opacity / 100,
            )
            self._floating_clock.set_preferences(clock)
        if self._quick_note is not None:
            self._quick_note.bind_profile(self._active_profile_id)

    def _refresh_sidebar_icons(self, *_arguments: object) -> None:
        tokens = self.theme_manager.active_tokens
        self.sidebar.refresh_theme_icons(tokens)
        if self.contacts_page is not None:
            self.contacts_page.refresh_action_icons(tokens)
        if self.notes_page is not None:
            self.notes_page.refresh_action_icons(tokens)
        if self.reminders_page is not None:
            self.reminders_page.refresh_action_icons(tokens)
        if self.settings_page is not None:
            self.settings_page.refresh_action_icons(tokens)
        if self.assistant_page is not None:
            self.assistant_page.refresh_action_icons(tokens)
        self._refresh_tray_menu()

    def _start_tray(self) -> None:
        self._tray_adapter.start(
            on_show=self.show_main_window,
            on_mini_mode=self.show_mini_mode,
            on_quick_note=self.show_quick_note,
            on_floating_clock=self.show_floating_clock,
            on_quit=self._confirm_exit,
        )
        self._refresh_tray_menu()

    def _refresh_tray_menu(self) -> None:
        menu = self._tray_adapter.context_menu()
        if menu is None:
            return
        apply_tray_menu_style(menu)

    def _apply_shell_preferences(self) -> None:
        application = QApplication.instance()
        tray_ok = self._tray_adapter.tray_icon() is not None
        keep_alive = tray_ok and (
            self._preferences.close_to_tray or self._preferences.minimize_to_tray
        )
        if isinstance(application, QApplication):
            application.setQuitOnLastWindowClosed(not keep_alive)
        if self._preference_service is None:
            return
        capability = self._startup_adapter.capability()
        if capability.supported:
            try:
                self._startup_adapter.set_enabled(
                    self._preferences.startup_enabled,
                    default_startup_command(),
                )
            except (OSError, RuntimeError, ValueError):
                pass

    def _shutdown_shell_windows(self) -> None:
        if self._mini_mode is not None:
            self._mini_mode.prepare_shutdown()
        if self._quick_note is not None:
            self._quick_note.prepare_shutdown()
        for window in (self._mini_mode, self._quick_note, self._floating_clock):
            if window is not None:
                window.close()

    @property
    def restart_requested(self) -> bool:
        """Return whether the process should relaunch after a restore."""
        return self._restart_requested

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Record recent user activity for optional idle locking."""
        if event.type() in {
            QEvent.Type.MouseMove,
            QEvent.Type.MouseButtonPress,
            QEvent.Type.KeyPress,
        }:
            self._last_activity = monotonic()
        return super().eventFilter(watched, event)

    def lock_application(self) -> None:
        """Hide the shell and require the lock password when locking is enabled."""
        if self._lock_service is None or not self._lock_service.is_enabled() or self._locking:
            return
        self._locking = True
        self._ui_locked = True
        self._hide_shell_for_lock()
        self._set_shortcuts_enabled(False)
        if self.reminder_scheduler is not None:
            self.reminder_scheduler.set_lock_privacy(True)
        if self.engagement_notifier is not None:
            self.engagement_notifier.set_paused(True)
        unlocked = prompt_unlock(self._lock_service, self)
        self._locking = False
        if unlocked:
            self._ui_locked = False
            self._set_shortcuts_enabled(True)
            if self.reminder_scheduler is not None:
                self.reminder_scheduler.set_lock_privacy(False)
            if self.engagement_notifier is not None:
                self.engagement_notifier.set_paused(False)
            self._restore_shell_after_lock()
            self._last_activity = monotonic()
            return
        self.quit_application()

    def _hide_shell_for_lock(self) -> None:
        mini_visible = self._mini_mode is not None and self._mini_mode.isVisible()
        note_visible = self._quick_note is not None and self._quick_note.isVisible()
        clock_visible = self._floating_clock is not None and self._floating_clock.isVisible()
        self._lock_hidden_windows = (mini_visible, note_visible, clock_visible)
        if self._mini_mode is not None:
            self._mini_mode.hide()
        if self._quick_note is not None:
            self._quick_note.hide()
        if self._floating_clock is not None:
            self._floating_clock.hide()
        self.hide()

    def _restore_shell_after_lock(self) -> None:
        mini_visible, note_visible, clock_visible = self._lock_hidden_windows
        if mini_visible and self._mini_mode is not None:
            self._mini_mode.show()
            self.hide()
        else:
            self.show_main_window()
        if note_visible and self._quick_note is not None:
            self._quick_note.show()
            self._quick_note.raise_()
        if clock_visible and self._floating_clock is not None:
            self._floating_clock.show()
            self._floating_clock.raise_()

    def _set_shortcuts_enabled(self, enabled: bool) -> None:
        for shortcut in self._shortcuts:
            shortcut.setEnabled(enabled)

    def _maybe_idle_lock(self) -> None:
        if self._lock_service is None or not self._lock_service.is_enabled():
            return
        minutes = self._lock_service.idle_lock_minutes()
        if minutes <= 0:
            return
        if monotonic() - self._last_activity >= minutes * 60:
            self.lock_application()

    def _run_scheduled_backup(self) -> None:
        if self._backup_service is None:
            return
        try:
            self._backup_service.maybe_run_scheduled()
        except (BackupValidationError, OSError):
            if self.settings_page is not None:
                self.settings_page.note_scheduled_backup_failure()
            if self.isVisible():
                show_warning(
                    self,
                    "پشتیبان زمان‌بندی‌شده",
                    "پشتیبان زمان‌بندی‌شده انجام نشد. پوشه پشتیبان و فضای دیسک را بررسی کنید.",
                )
            return

    def _restore_from_backup(self, path: str) -> None:
        if self._backup_service is None or self._dispose_database is None:
            return
        if self.reminder_scheduler is not None:
            self.reminder_scheduler.stop()
        try:
            report = self._backup_service.restore(
                Path(path),
                dispose_connections=self._dispose_database,
            )
        except (BackupValidationError, OSError) as exc:
            if self._reopen_database is not None:
                self._reopen_database()
            show_warning(self, "بازیابی", str(exc))
            return
        show_info(self, "بازیابی", report.message)
        self._restart_requested = True
        self.quit_application()
