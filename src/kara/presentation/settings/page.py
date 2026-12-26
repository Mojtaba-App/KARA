"""Searchable settings center for profile-owned preferences and local profiles."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from kara.about import (
    CONTACT_EMAIL,
    ISSUES_URL,
    MAILTO_URL,
    PRODUCT_NAME,
    PRODUCT_SUMMARY,
    PRODUCT_TAGLINE,
    REPOSITORY_URL,
    version_label,
)
from kara.application.assistant.service import AssistantService
from kara.application.backup.service import BackupService
from kara.application.preferences.service import PreferenceService
from kara.application.profiles.service import ProfileService
from kara.application.security.service import LockService
from kara.domain.assistant import (
    DEFAULT_ASSISTANT_GUIDE,
    DEFAULT_MODELS,
    MAX_GUIDE_LENGTH,
    OFFICIAL_BASE_URLS,
    PROVIDER_COMPATIBLE,
    PROVIDER_GAPGPT,
    PROVIDER_LABELS,
    AssistantValidationError,
)
from kara.domain.backup import BackupSettings, BackupValidationError
from kara.domain.preferences import (
    CONTACT_COLUMNS,
    PreferenceSet,
    PreferenceValidationError,
    preference_set_from_mapping,
)
from kara.domain.profiles import ProfileValidationError
from kara.domain.reminders import format_local_due, system_timezone_id
from kara.domain.security import MAX_PASSWORD_LENGTH, LockoutError, LockValidationError
from kara.domain.shortcuts import DEFAULT_SHORTCUTS, ShortcutValidationError, validate_sequence
from kara.presentation.action_icons import apply_action_icon, current_action_colors
from kara.presentation.assistant.fields import mark_skip_assistant
from kara.presentation.branding import load_brand_pixmap
from kara.presentation.design_system import ThemeTokens
from kara.presentation.flow_layout import FlowLayout, wrap_button
from kara.presentation.icons import section_icon
from kara.presentation.input_limits import limit_line_edit, limit_plain_text
from kara.presentation.messages import (
    MessageKind,
    ask_confirm,
    ask_delete,
    ask_text,
    set_status,
    show_info,
    show_warning,
)
from kara.presentation.rtl import apply_rtl_inputs, mark_latin_input

_SECTIONS = (
    ("general", "عمومی"),
    ("appearance", "ظاهر"),
    ("dashboard", "داشبورد"),
    ("clock", "ساعت و تقویم"),
    ("contacts", "مخاطبین"),
    ("notes", "یادداشت‌ها"),
    ("reminders", "یادآوری‌ها"),
    ("notifications", "اعلان‌ها"),
    ("shortcuts", "میانبرها"),
    ("profiles", "پروفایل‌ها"),
    ("data", "داده"),
    ("backup", "پشتیبان"),
    ("security", "امنیت"),
    ("assistant", "دستیار هوشمند"),
    ("about", "درباره"),
)
_SECTION_ICONS = {
    "general": "sliders",
    "appearance": "palette",
    "dashboard": "dashboard",
    "clock": "clock",
    "contacts": "contacts",
    "notes": "notes",
    "reminders": "reminders",
    "notifications": "bell",
    "shortcuts": "keyboard",
    "profiles": "user",
    "data": "backup",
    "backup": "backup",
    "security": "lock",
    "assistant": "spark",
    "about": "info",
}
_SECTION_KEYWORDS = {
    "general": "عمومی زبان تأیید حذف شروع ویندوز سینی",
    "appearance": "ظاهر پوسته رنگ قلم اندازه تراکم سایدبار",
    "dashboard": "داشبورد چیدمان ابزارک",
    "clock": "ساعت تقویم منطقه زمانی رقم فارسی ثانیه",
    "contacts": "مخاطبین ستون صفحه تکراری",
    "notes": "یادداشت ذخیره خودکار",
    "reminders": "یادآوری اعلان نگهداری فعالیت",
    "notifications": "اعلان داخل برنامه دوره‌ای ساعت ذخیره یادداشت رمز یادآوری",
    "shortcuts": "میانبر صفحه کلید",
    "profiles": "پروفایل تعویض",
    "data": "داده خروجی ورود تنظیمات",
    "backup": "پشتیبان بازگردانی بازیابی پوشه زمان‌بندی",
    "security": "امنیت قفل گذرواژه بازیابی بی‌کاری رمز",
    "assistant": "دستیار هوش مصنوعی کلید جی پی تی کلاد گوگل گپ جی پی تی اتصال راهنما",
    "about": "درباره نسخه مخزن گیتهاب ایشیو رایانامه ایمیل پیشنهاد ارتباط",
}
_BACKUP_KIND_LABELS = {
    "manual": "دستی",
    "scheduled": "زمان‌بندی‌شده",
    "recovery": "بازیابی",
}
_BACKUP_STATUS_LABELS = {
    "ok": "موفق",
    "failed": "ناموفق",
}
_COLUMN_LABELS = {
    "name": "نام",
    "mobile": "شماره همراه",
    "organization": "سازمان",
    "department": "واحد",
    "job_title": "عنوان شغلی",
    "email": "رایانامه",
}


class SettingsPage(QWidget):
    """RTL settings center with search, section reset, import/export, and profiles."""

    preferences_changed = Signal()
    profile_changed = Signal(str)
    restore_requested = Signal(str)
    lock_requested = Signal()

    def __init__(
        self,
        preference_service: PreferenceService,
        profile_service: ProfileService,
        profile_id: str,
        parent: QWidget | None = None,
        backup_service: BackupService | None = None,
        lock_service: LockService | None = None,
        assistant_service: AssistantService | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SettingsPage")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._preferences = preference_service
        self._profiles = profile_service
        self._backup = backup_service
        self._lock = lock_service
        self._assistant = assistant_service
        self._profile_id = profile_id
        self._loading = False
        self._dirty = False
        self._single_line_labels: list[QLabel] = []
        self._icon_text, self._icon_muted, self._icon_surface = current_action_colors()

        self.page_hint = QLabel("جست‌وجو، شخصی‌سازی و مدیریت تنظیمات این پروفایل")
        self.page_hint.setObjectName("SettingsPageHint")
        self.page_hint.setWordWrap(True)
        self.page_hint.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignVCenter
        )
        self.section_title = QLabel("عمومی")
        self.section_title.setObjectName("SettingsSectionTitle")
        self.section_title.setWordWrap(False)
        self._prefer_single_line(self.section_title)
        self.section_title.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.section_title.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignVCenter
        )

        self.search_input = QLineEdit()
        self.search_input.setObjectName("SettingsSearch")
        self.search_input.setAccessibleName("جست‌وجو در تنظیمات")
        self.search_input.setPlaceholderText("جست‌وجوی بخش تنظیمات…")
        self.section_list = QListWidget()
        self.section_list.setObjectName("SettingsSections")
        self.section_list.setAccessibleName("فهرست بخش‌های تنظیمات")
        self.section_list.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.stack = QStackedWidget()
        self.stack.setObjectName("SettingsStack")
        self.status_label = QLabel()
        self.status_label.setObjectName("MutedText")
        self.status_label.setWordWrap(True)

        self._build_controls()
        self._build_layout()
        apply_rtl_inputs(self)
        mark_latin_input(self.accent_input)
        mark_latin_input(self.background_input)
        mark_latin_input(self.timezone_input)
        mark_latin_input(self.backup_directory_input)
        mark_skip_assistant(self.search_input)
        for field in (
            self.lock_enable_password_input,
            self.lock_enable_confirm_input,
            self.lock_current_password_input,
            self.lock_new_password_input,
            self.lock_new_confirm_input,
            self.lock_disable_password_input,
        ):
            mark_latin_input(field)
        self.refresh_action_icons()
        self._connect_dirty_tracking()
        self.reload()

    @property
    def profile_id(self) -> str:
        """Return the profile whose preferences are currently shown."""
        return self._profile_id

    def bind_profile(self, profile_id: str) -> None:
        """Show preferences for another local profile."""
        self._profile_id = profile_id
        self.reload()

    def refresh_action_icons(self, tokens: ThemeTokens | None = None) -> None:
        """Reapply related settings-action icons for the current theme."""
        if tokens is not None:
            self._icon_text = tokens.text
            self._icon_muted = tokens.muted
            self._icon_surface = tokens.surface
        else:
            self._icon_text, self._icon_muted, self._icon_surface = current_action_colors()
        mapping = (
            (self.save_button, "check"),
            (self.reset_section_button, "restore"),
            (self.export_button, "export"),
            (self.import_button, "import"),
            (self.reset_all_button, "trash"),
            (self.create_profile_button, "plus"),
            (self.rename_profile_button, "edit"),
            (self.deactivate_profile_button, "trash"),
            (self.switch_profile_button, "user"),
            (self.backup_browse_button, "folder"),
            (self.backup_now_button, "backup"),
            (self.backup_restore_button, "restore"),
            (self.backup_save_button, "check"),
            (self.lock_enable_button, "lock"),
            (self.lock_change_button, "edit"),
            (self.lock_disable_button, "unlock"),
            (self.lock_now_button, "lock"),
            (self.assistant_test_button, "spark"),
            (self.assistant_clear_key_button, "trash"),
            (self.assistant_restore_guide_button, "restore"),
            (self.about_open_repo_button, "link"),
            (self.about_open_issues_button, "link"),
            (self.about_mail_button, "export"),
            (self.about_copy_email_button, "copy"),
        )
        self._refresh_section_icons()
        for button, icon_name in mapping:
            apply_action_icon(
                button,
                icon_name,
                text=self._icon_text,
                muted=self._icon_muted,
                surface=self._icon_surface,
            )

    def reload(self) -> None:
        """Load the current profile snapshot into the form controls."""
        snapshot = self._preferences.load(self._profile_id)
        self._loading = True
        self.confirm_checkbox.setChecked(snapshot.confirm_destructive)
        self.startup_checkbox.setChecked(snapshot.startup_enabled)
        self.close_to_tray_checkbox.setChecked(snapshot.close_to_tray)
        self.minimize_to_tray_checkbox.setChecked(snapshot.minimize_to_tray)
        self.floating_clock_on_top_checkbox.setChecked(snapshot.floating_clock_always_on_top)
        self.floating_clock_opacity_spin.setValue(snapshot.floating_clock_opacity)
        self.accent_input.setText(snapshot.accent)
        self.background_input.setText(snapshot.background)
        self.font_size_spin.setValue(snapshot.font_size)
        self.density_selector.setCurrentIndex(
            max(self.density_selector.findData(snapshot.density), 0)
        )
        self.radius_spin.setValue(snapshot.radius)
        self.sidebar_spin.setValue(snapshot.sidebar_width)
        self.animations_checkbox.setChecked(snapshot.animations)
        self.clock_24_checkbox.setChecked(snapshot.clock_use_24_hour)
        self.clock_seconds_checkbox.setChecked(snapshot.clock_show_seconds)
        self.clock_persian_checkbox.setChecked(snapshot.clock_persian_numerals)
        self.timezone_input.setText(snapshot.clock_timezone)
        self.page_size_spin.setValue(snapshot.contacts_page_size)
        for key, checkbox in self.column_checks.items():
            checkbox.setChecked(key in snapshot.contacts_visible_columns)
        self.match_phone_checkbox.setChecked(snapshot.contacts_match_phone)
        self.match_email_checkbox.setChecked(snapshot.contacts_match_email)
        self.match_name_checkbox.setChecked(snapshot.contacts_match_name_organization)
        self.notes_layout_selector.setCurrentIndex(
            max(self.notes_layout_selector.findData(snapshot.notes_layout_mode), 0)
        )
        self.autosave_checkbox.setChecked(snapshot.notes_autosave_enabled)
        self.autosave_spin.setValue(snapshot.notes_autosave_ms)
        self.notify_default_checkbox.setChecked(snapshot.reminders_notify_default)
        self.retention_spin.setValue(snapshot.activity_retention_days)
        self.prefer_in_app_checkbox.setChecked(snapshot.prefer_in_app_notifications)
        self.engagement_checkbox.setChecked(snapshot.engagement_notifications_enabled)
        self.engagement_spin.setValue(snapshot.engagement_notifications_per_hour)
        self.assistant_enabled_checkbox.setChecked(snapshot.assistant_enabled)
        self.assistant_field_checkbox.setChecked(snapshot.assistant_field_assist)
        self.assistant_confirm_checkbox.setChecked(snapshot.assistant_confirm_send)
        self.assistant_provider_selector.setCurrentIndex(
            max(self.assistant_provider_selector.findData(snapshot.assistant_provider), 0)
        )
        self.assistant_model_input.setText(snapshot.assistant_model)
        self.assistant_gapgpt_url_input.setText(snapshot.assistant_gapgpt_base_url)
        self.assistant_compatible_url_input.setText(snapshot.assistant_compatible_base_url)
        self.assistant_guide_input.setPlainText(snapshot.assistant_guide)
        self.assistant_key_input.clear()
        self._refresh_assistant_fields()
        for row, action in enumerate(DEFAULT_SHORTCUTS):
            item = self.shortcut_table.item(row, 1)
            if item is not None:
                item.setText(snapshot.shortcuts[action.key])
        self._reload_profiles()
        self._reload_backup()
        self._reload_security()
        self._loading = False
        self._dirty = False

    def has_unsaved_changes(self) -> bool:
        """Return whether preference controls differ from the last loaded snapshot."""
        return self._dirty

    def _mark_dirty(self, *_arguments: object) -> None:
        if not self._loading:
            self._dirty = True

    def _connect_dirty_tracking(self) -> None:
        for checkbox in (
            self.confirm_checkbox,
            self.startup_checkbox,
            self.close_to_tray_checkbox,
            self.minimize_to_tray_checkbox,
            self.floating_clock_on_top_checkbox,
            self.animations_checkbox,
            self.clock_24_checkbox,
            self.clock_seconds_checkbox,
            self.clock_persian_checkbox,
            self.match_phone_checkbox,
            self.match_email_checkbox,
            self.match_name_checkbox,
            self.autosave_checkbox,
            self.notify_default_checkbox,
            self.prefer_in_app_checkbox,
            self.engagement_checkbox,
            self.assistant_enabled_checkbox,
            self.assistant_field_checkbox,
            self.assistant_confirm_checkbox,
            *self.column_checks.values(),
        ):
            checkbox.toggled.connect(self._mark_dirty)
        for spin in (
            self.floating_clock_opacity_spin,
            self.font_size_spin,
            self.radius_spin,
            self.sidebar_spin,
            self.page_size_spin,
            self.autosave_spin,
            self.retention_spin,
            self.engagement_spin,
        ):
            spin.valueChanged.connect(self._mark_dirty)
        for combo in (
            self.density_selector,
            self.notes_layout_selector,
            self.assistant_provider_selector,
        ):
            combo.currentIndexChanged.connect(self._mark_dirty)
        for edit in (
            self.accent_input,
            self.background_input,
            self.timezone_input,
            self.assistant_model_input,
            self.assistant_gapgpt_url_input,
            self.assistant_compatible_url_input,
            self.assistant_key_input,
        ):
            edit.textChanged.connect(self._mark_dirty)
        self.assistant_guide_input.textChanged.connect(self._mark_dirty)
        self.shortcut_table.itemChanged.connect(self._mark_dirty)

    def _build_controls(self) -> None:
        self.confirm_checkbox = QCheckBox("تأیید عملیات حذف و بازنشانی")
        self.startup_checkbox = QCheckBox("اجرا همراه با ورود به ویندوز")
        self.close_to_tray_checkbox = QCheckBox("بستن پنجره به سینی سیستم")
        self.minimize_to_tray_checkbox = QCheckBox("کمینه کردن به سینی سیستم")
        self.floating_clock_on_top_checkbox = QCheckBox("ساعت شناور همیشه بالا")
        self.floating_clock_opacity_spin = QSpinBox()
        self.floating_clock_opacity_spin.setRange(45, 100)
        self.accent_input = QLineEdit()
        self.background_input = QLineEdit()
        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(9, 18)
        self.density_selector = QComboBox()
        self.density_selector.addItem("راحت", "comfortable")
        self.density_selector.addItem("فشرده", "compact")
        self.radius_spin = QSpinBox()
        self.radius_spin.setRange(0, 20)
        self.sidebar_spin = QSpinBox()
        self.sidebar_spin.setRange(180, 320)
        self.animations_checkbox = QCheckBox("نمایش حرکت‌های رابط")
        self.clock_24_checkbox = QCheckBox("قالب ۲۴ ساعته")
        self.clock_seconds_checkbox = QCheckBox("نمایش ثانیه")
        self.clock_persian_checkbox = QCheckBox("رقم فارسی")
        self.timezone_input = QLineEdit()
        self.timezone_input.setPlaceholderText("خالی یعنی منطقه زمانی سیستم")
        self.page_size_spin = QSpinBox()
        self.page_size_spin.setRange(10, 200)
        self.column_checks = {key: QCheckBox(_COLUMN_LABELS[key]) for key in CONTACT_COLUMNS}
        self.match_phone_checkbox = QCheckBox("تطبیق شماره")
        self.match_email_checkbox = QCheckBox("تطبیق رایانامه")
        self.match_name_checkbox = QCheckBox("تطبیق نام و سازمان")
        self.notes_layout_selector = QComboBox()
        self.notes_layout_selector.addItem("فهرست", "list")
        self.notes_layout_selector.addItem("کارت", "card")
        self.autosave_checkbox = QCheckBox("ذخیره خودکار یادداشت")
        self.autosave_spin = QSpinBox()
        self.autosave_spin.setRange(300, 5000)
        self.notify_default_checkbox = QCheckBox("اعلان پیش‌فرض یادآوری جدید")
        self.retention_spin = QSpinBox()
        self.retention_spin.setRange(1, 3650)
        self.prefer_in_app_checkbox = QCheckBox("ترجیح اعلان داخل برنامه")
        self.engagement_checkbox = QCheckBox("یادآوری دوره‌ای هنگام اجرای برنامه")
        self.engagement_spin = QSpinBox()
        self.engagement_spin.setRange(1, 4)
        self.engagement_note = QLabel(
            "این یادآوری‌ها چند بار در ساعت از سینی ویندوز نشان داده می‌شوند و محتوای شخصی ندارند. "
            "هنگام قفل برنامه متوقف می‌شوند. "
            "با ترجیح اعلان داخل برنامه، یادآوری دوره‌ای خاموش می‌ماند."
        )
        self.engagement_note.setWordWrap(True)
        self.engagement_note.setObjectName("MutedText")
        self.shortcut_table = QTableWidget(len(DEFAULT_SHORTCUTS), 2)
        self.shortcut_table.setHorizontalHeaderLabels(["فرمان", "میانبر"])
        self.shortcut_table.verticalHeader().setVisible(False)
        self.shortcut_table.horizontalHeader().setStretchLastSection(True)
        self.shortcut_table.setMinimumHeight(180)
        for row, action in enumerate(DEFAULT_SHORTCUTS):
            name_item = QTableWidgetItem(action.label)
            name_item.setFlags(name_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            name_item.setData(Qt.ItemDataRole.UserRole, action.key)
            self.shortcut_table.setItem(row, 0, name_item)
            self.shortcut_table.setItem(row, 1, QTableWidgetItem(action.default_sequence))
        self.profile_selector = QComboBox()
        self.profile_selector.setObjectName("ProfileSelector")
        self.create_profile_button = self._button(
            "پروفایل جدید", "SecondaryAction", "ایجاد پروفایل"
        )
        self.rename_profile_button = self._button(
            "تغییر نام", "SecondaryAction", "تغییر نام پروفایل"
        )
        self.deactivate_profile_button = self._button(
            "غیرفعال کردن", "DangerAction", "غیرفعال کردن پروفایل"
        )
        self.switch_profile_button = self._button(
            "انتخاب این پروفایل", "PrimaryAction", "انتخاب پروفایل"
        )
        self.reset_section_button = self._button(
            "بازنشانی این بخش", "SecondaryAction", "بازنشانی بخش جاری"
        )
        self.reset_all_button = self._button(
            "بازنشانی همه تنظیمات", "DangerAction", "بازنشانی همه تنظیمات"
        )
        self.export_button = self._button("خروجی تنظیمات", "SecondaryAction", "خروجی تنظیمات")
        self.import_button = self._button("ورود تنظیمات", "SecondaryAction", "ورود تنظیمات")
        self.save_button = self._button("ذخیره تغییرات", "PrimaryAction", "ذخیره تغییرات تنظیمات")
        self._build_backup_controls()
        self._build_security_controls()
        self._build_assistant_controls()

        for key, label in _SECTIONS:
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.section_list.addItem(item)
        self.section_list.setIconSize(QSize(18, 18))
        self._refresh_section_icons()
        self.section_list.setCurrentRow(0)
        self.section_list.currentRowChanged.connect(self._on_section_changed)
        self.search_input.textChanged.connect(self._filter_sections)
        self.save_button.clicked.connect(self._save)
        self.reset_section_button.clicked.connect(self._reset_section)
        self.reset_all_button.clicked.connect(self._reset_all)
        self.export_button.clicked.connect(self._export)
        self.import_button.clicked.connect(self._import)
        self.create_profile_button.clicked.connect(self._create_profile)
        self.rename_profile_button.clicked.connect(self._rename_profile)
        self.deactivate_profile_button.clicked.connect(self._deactivate_profile)
        self.switch_profile_button.clicked.connect(self._switch_profile)

    def _password_input(self, object_name: str, accessible_name: str) -> QLineEdit:
        field = QLineEdit()
        field.setObjectName(object_name)
        field.setEchoMode(QLineEdit.EchoMode.Password)
        field.setAccessibleName(accessible_name)
        field.setPlaceholderText(accessible_name)
        limit_line_edit(field, MAX_PASSWORD_LENGTH)
        mark_latin_input(field)
        return field

    def _button(self, text: str, object_name: str, accessible_name: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName(object_name)
        button.setAccessibleName(accessible_name)
        wrap_button(button)
        return button

    def _build_layout(self) -> None:
        pages = {
            "general": self._form(
                self.confirm_checkbox,
                self.startup_checkbox,
                self.close_to_tray_checkbox,
                self.minimize_to_tray_checkbox,
            ),
            "appearance": self._appearance_form(),
            "dashboard": self._note_page(
                "چیدمان ابزارهای داشبورد از دکمه «تنظیم چیدمان» ذخیره می‌شود."
            ),
            "clock": self._clock_form(),
            "contacts": self._contacts_form(),
            "notes": self._notes_form(),
            "reminders": self._form(
                self.notify_default_checkbox,
                self._labeled("نگهداری فعالیت (روز)", self.retention_spin),
            ),
            "notifications": self._form(
                self.prefer_in_app_checkbox,
                self.engagement_checkbox,
                self._labeled("تعداد یادآوری دوره‌ای در ساعت", self.engagement_spin),
                self.engagement_note,
            ),
            "shortcuts": self._form(self.shortcut_table),
            "profiles": self._profiles_form(),
            "data": self._data_form(),
            "backup": self._backup_form(),
            "security": self._security_form(),
            "assistant": self._assistant_form(),
            "about": self._about_page(),
        }
        for key, _label in _SECTIONS:
            self.stack.addWidget(self._scroll_page(pages[key]))

        nav_card = QFrame()
        nav_card.setObjectName("SettingsNavCard")
        nav_card.setMinimumWidth(180)
        nav_layout = QVBoxLayout(nav_card)
        nav_layout.setContentsMargins(10, 10, 10, 10)
        nav_layout.setSpacing(8)
        self.search_input.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        nav_layout.addWidget(self.search_input)
        nav_layout.addWidget(self.section_list, 1)

        content_card = QFrame()
        content_card.setObjectName("SettingsContentCard")
        content_layout = QVBoxLayout(content_card)
        content_layout.setContentsMargins(12, 10, 12, 10)
        content_layout.setSpacing(8)
        content_layout.addWidget(self.section_title)
        content_layout.addWidget(self.stack, 1)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setObjectName("SettingsSplitter")
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.splitter.addWidget(nav_card)
        self.splitter.addWidget(content_card)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 3)

        toolbar_card = QFrame()
        toolbar_card.setObjectName("SettingsToolbar")
        toolbar_layout = QVBoxLayout(toolbar_card)
        toolbar_layout.setContentsMargins(10, 8, 10, 8)
        actions = FlowLayout(spacing=8)
        for button in (
            self.save_button,
            self.reset_section_button,
            self.export_button,
            self.import_button,
            self.reset_all_button,
        ):
            wrap_button(button)
            actions.addWidget(button)
        toolbar_layout.addLayout(actions)

        host = QWidget()
        host.setObjectName("SettingsPageHost")
        host_layout = QVBoxLayout(host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.setSpacing(8)
        host_layout.addWidget(self.page_hint)
        self.splitter.setMinimumHeight(240)
        host_layout.addWidget(self.splitter, 1)
        host_layout.addWidget(toolbar_card)
        host_layout.addWidget(self.status_label)

        self._page_host = host
        self._page_scroll = QScrollArea()
        self._page_scroll.setObjectName("SettingsPageScroll")
        self._page_scroll.setWidgetResizable(True)
        self._page_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._page_scroll.setWidget(host)
        self._page_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._page_scroll)

    def showEvent(self, event: QShowEvent) -> None:
        """Fit the settings workspace to the visible page area."""
        super().showEvent(event)
        self._fit_page_host()

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Stack sections and content on narrow windows."""
        super().resizeEvent(event)
        self._fit_page_host()

    def _fit_page_host(self) -> None:
        """Keep the settings workspace usable on compact windows."""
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
        self._fit_single_line_labels()
        orientation = Qt.Orientation.Vertical if self.width() < 700 else Qt.Orientation.Horizontal
        if self.splitter.orientation() != orientation:
            self.splitter.setOrientation(orientation)
            if orientation is Qt.Orientation.Vertical:
                self.splitter.setSizes([max(160, self.height() // 3), max(240, self.height() // 2)])
            else:
                self.splitter.setSizes(
                    [max(180, int(self.width() * 0.28)), max(320, int(self.width() * 0.68))]
                )

    def _scroll_page(self, widget: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setObjectName("SettingsSectionScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(widget)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        return scroll

    def _on_section_changed(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        if 0 <= index < len(_SECTIONS):
            self.section_title.setText(_SECTIONS[index][1])

    def _appearance_form(self) -> QWidget:
        form = QFormLayout()
        form.addRow("رنگ تأکید", self.accent_input)
        form.addRow("رنگ پس‌زمینه", self.background_input)
        form.addRow("اندازه قلم", self.font_size_spin)
        form.addRow("تراکم", self.density_selector)
        form.addRow("شعاع گوشه", self.radius_spin)
        form.addRow("عرض نوار کناری", self.sidebar_spin)
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(8)
        layout.addLayout(form)
        theme_note = QLabel("پوسته را از صفحه داشبورد تغییر دهید تا روی کل برنامه اعمال شود.")
        theme_note.setObjectName("MutedText")
        self._prefer_single_line(theme_note)
        layout.addWidget(theme_note)
        layout.addWidget(self.animations_checkbox)
        layout.addStretch(1)
        return host

    def _clock_form(self) -> QWidget:
        return self._form(
            self.clock_24_checkbox,
            self.clock_seconds_checkbox,
            self.clock_persian_checkbox,
            self._labeled("منطقه زمانی", self.timezone_input),
            self.floating_clock_on_top_checkbox,
            self._labeled("شفافیت ساعت شناور", self.floating_clock_opacity_spin),
        )

    def _contacts_form(self) -> QWidget:
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(8)
        layout.addWidget(self._labeled("اندازه صفحه", self.page_size_spin))
        columns = FlowLayout(spacing=8)
        for checkbox in self.column_checks.values():
            columns.addWidget(checkbox)
        layout.addLayout(columns)
        layout.addWidget(self.match_phone_checkbox)
        layout.addWidget(self.match_email_checkbox)
        layout.addWidget(self.match_name_checkbox)
        layout.addStretch(1)
        return host

    def _notes_form(self) -> QWidget:
        return self._form(
            self._labeled("نمای پیش‌فرض", self.notes_layout_selector),
            self.autosave_checkbox,
            self._labeled("فاصله ذخیره خودکار (میلی‌ثانیه)", self.autosave_spin),
        )

    def _profiles_form(self) -> QWidget:
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(8)
        layout.addWidget(self.profile_selector)
        row = FlowLayout(spacing=8)
        for button in (
            self.switch_profile_button,
            self.create_profile_button,
            self.rename_profile_button,
            self.deactivate_profile_button,
        ):
            wrap_button(button)
            row.addWidget(button)
        layout.addLayout(row)
        hint = QLabel("هر پروفایل داده و تنظیمات جدا دارد. غیرفعال‌سازی داده‌ها را حذف نمی‌کند.")
        hint.setObjectName("MutedText")
        self._prefer_single_line(hint)
        layout.addWidget(hint)
        layout.addStretch(1)
        return host

    def _build_backup_controls(self) -> None:
        self.backup_directory_input = QLineEdit()
        self.backup_directory_input.setPlaceholderText("پوشه پیش‌فرض داده برنامه")
        self.backup_browse_button = self._button(
            "انتخاب پوشه", "SecondaryAction", "انتخاب پوشه پشتیبان"
        )
        self.backup_retention_spin = QSpinBox()
        self.backup_retention_spin.setRange(1, 90)
        self.backup_schedule_checkbox = QCheckBox("پشتیبان زمان‌بندی‌شده")
        self.backup_interval_spin = QSpinBox()
        self.backup_interval_spin.setRange(1, 168)
        self.backup_now_button = self._button(
            "تهیه پشتیبان اکنون", "PrimaryAction", "تهیه پشتیبان اکنون"
        )
        self.backup_restore_button = self._button(
            "بازیابی از فایل", "DangerAction", "بازیابی از فایل پشتیبان"
        )
        self.backup_save_button = self._button(
            "ذخیره تنظیم پشتیبان", "SecondaryAction", "ذخیره تنظیم پشتیبان"
        )
        self.backup_history = QTableWidget(0, 4)
        self.backup_history.setObjectName("BackupHistory")
        self.backup_history.setHorizontalHeaderLabels(["زمان", "نوع", "وضعیت", "اندازه"])
        self.backup_history.verticalHeader().setVisible(False)
        self.backup_history.horizontalHeader().setStretchLastSection(True)
        self.backup_history.setMinimumHeight(120)
        self.backup_history.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.backup_history.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.backup_history.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.backup_history.setAccessibleName("فهرست پشتیبان‌ها")
        self.backup_browse_button.clicked.connect(self._browse_backup_directory)
        self.backup_now_button.clicked.connect(self._create_backup_now)
        self.backup_restore_button.clicked.connect(self._request_restore)
        self.backup_save_button.clicked.connect(self._save_backup_settings)

    def _build_security_controls(self) -> None:
        self.lock_status_label = QLabel()
        self.lock_enable_password_input = self._password_input(
            "LockEnablePassword", "گذرواژه جدید قفل"
        )
        self.lock_enable_confirm_input = self._password_input(
            "LockEnableConfirm", "تکرار گذرواژه جدید"
        )
        self.lock_current_password_input = self._password_input(
            "LockCurrentPassword", "گذرواژه فعلی"
        )
        self.lock_new_password_input = self._password_input("LockNewPassword", "گذرواژه جدید")
        self.lock_new_confirm_input = self._password_input("LockNewConfirm", "تکرار گذرواژه جدید")
        self.lock_disable_password_input = self._password_input(
            "LockDisablePassword", "گذرواژه فعلی برای غیرفعال‌سازی"
        )
        self.lock_enable_button = self._button(
            "فعال‌سازی قفل", "PrimaryAction", "فعال‌سازی قفل برنامه"
        )
        self.lock_change_button = self._button(
            "تغییر گذرواژه", "SecondaryAction", "تغییر گذرواژه قفل"
        )
        self.lock_disable_button = self._button(
            "غیرفعال کردن قفل", "DangerAction", "غیرفعال کردن قفل برنامه"
        )
        self.lock_now_button = self._button("قفل کردن اکنون", "SecondaryAction", "قفل کردن اکنون")
        self.idle_lock_spin = QSpinBox()
        self.idle_lock_spin.setRange(0, 240)
        self.encryption_note = QLabel()
        self.encryption_note.setWordWrap(True)
        self.encryption_note.setObjectName("MutedText")
        self.lock_enable_button.clicked.connect(self._enable_lock)
        self.lock_change_button.clicked.connect(self._change_lock_password)
        self.lock_disable_button.clicked.connect(self._disable_lock)
        self.lock_now_button.clicked.connect(self.lock_requested.emit)
        self.idle_lock_spin.editingFinished.connect(self._save_idle_lock)

    def _build_assistant_controls(self) -> None:
        self.assistant_enabled_checkbox = QCheckBox("فعال بودن دستیار هوشمند")
        self.assistant_field_checkbox = QCheckBox("پیشنهاد دستیار کنار فیلدهای متنی")
        self.assistant_confirm_checkbox = QCheckBox("تأیید یک‌باره ارسال متن در هر ورود به برنامه")
        self.assistant_guide_input = QPlainTextEdit()
        self.assistant_guide_input.setObjectName("AssistantGuideInput")
        self.assistant_guide_input.setAccessibleName("راهنمای هوش مصنوعی")
        self.assistant_guide_input.setPlaceholderText(
            "راهنمای کار دستیار را بنویسید تا مدل بداند باید چه کار کند."
        )
        self.assistant_guide_input.setMinimumHeight(160)
        limit_plain_text(self.assistant_guide_input, MAX_GUIDE_LENGTH)
        mark_skip_assistant(self.assistant_guide_input)
        self.assistant_restore_guide_button = self._button(
            "بازگردانی راهنمای پیش‌فرض",
            "SecondaryAction",
            "بازگردانی راهنمای پیش‌فرض دستیار",
        )
        self.assistant_restore_guide_button.clicked.connect(self._restore_assistant_guide)
        self.assistant_provider_selector = QComboBox()
        for provider, label in PROVIDER_LABELS.items():
            self.assistant_provider_selector.addItem(label, provider)
        self.assistant_model_input = QLineEdit()
        self.assistant_model_input.setAccessibleName("نام مدل دستیار")
        self.assistant_gapgpt_url_input = QLineEdit()
        self.assistant_gapgpt_url_input.setAccessibleName("نشانی پایه گپ جی‌پی‌تی")
        self.assistant_compatible_url_input = QLineEdit()
        self.assistant_compatible_url_input.setAccessibleName("نشانی پایه سازگار")
        self.assistant_official_url_label = QLabel()
        self._prefer_single_line(self.assistant_official_url_label)
        self.assistant_official_url_label.setObjectName("MutedText")
        self.assistant_key_input = QLineEdit()
        self.assistant_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.assistant_key_input.setAccessibleName("کلید ارائه‌کننده")
        self.assistant_key_input.setPlaceholderText("کلید را وارد کنید")
        self.assistant_key_status = QLabel()
        self.assistant_key_status.setObjectName("MutedText")
        self._prefer_single_line(self.assistant_key_status)
        self.assistant_note = QLabel(
            "کار روزمره کارا بدون اینترنت ادامه دارد. دستیار فقط پس از فعال‌سازی و ذخیره کلید "
            "به ارائه‌کننده وصل می‌شود. کلید در تنظیمات خروجی ذخیره نمی‌شود."
        )
        self._prefer_single_line(self.assistant_note)
        self.assistant_note.setObjectName("MutedText")
        self.assistant_test_button = self._button("تست اتصال", "PrimaryAction", "تست اتصال دستیار")
        self.assistant_clear_key_button = self._button(
            "حذف کلید", "DangerAction", "حذف کلید ارائه‌کننده"
        )
        self.assistant_test_status = QLabel()
        self.assistant_test_status.setObjectName("MutedText")
        self._prefer_single_line(self.assistant_test_status)
        for field in (
            self.assistant_model_input,
            self.assistant_gapgpt_url_input,
            self.assistant_compatible_url_input,
            self.assistant_key_input,
        ):
            mark_latin_input(field)
            mark_skip_assistant(field)
        mark_skip_assistant(self.search_input)
        mark_skip_assistant(self.accent_input)
        mark_skip_assistant(self.background_input)
        mark_skip_assistant(self.timezone_input)
        mark_skip_assistant(self.backup_directory_input)
        self.assistant_provider_selector.currentIndexChanged.connect(
            self._on_assistant_provider_changed
        )
        self.assistant_test_button.clicked.connect(self._test_assistant_connection)
        self.assistant_clear_key_button.clicked.connect(self._clear_assistant_key)

    def _assistant_form(self) -> QWidget:
        if self._assistant is None:
            return self._note_page("سرویس دستیار در این نشست در دسترس نیست.")
        actions = QWidget()
        actions_layout = FlowLayout(spacing=8)
        actions.setLayout(actions_layout)
        actions_layout.addWidget(self.assistant_test_button)
        actions_layout.addWidget(self.assistant_clear_key_button)
        return self._form(
            self.assistant_note,
            self.assistant_enabled_checkbox,
            self.assistant_field_checkbox,
            self.assistant_confirm_checkbox,
            self._labeled("ارائه‌کننده", self.assistant_provider_selector),
            self._labeled("مدل", self.assistant_model_input),
            self.assistant_official_url_label,
            self._labeled("نشانی پایه گپ جی‌پی‌تی", self.assistant_gapgpt_url_input),
            self._labeled("نشانی پایه سازگار", self.assistant_compatible_url_input),
            self._labeled("کلید ارائه‌کننده", self.assistant_key_input),
            self.assistant_key_status,
            actions,
            self.assistant_test_status,
            QLabel("راهنمای هوش مصنوعی"),
            self.assistant_guide_input,
            self.assistant_restore_guide_button,
        )

    def _refresh_section_icons(self) -> None:
        for index in range(self.section_list.count()):
            item = self.section_list.item(index)
            key = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
            if item is None or not isinstance(key, str):
                continue
            icon_name = _SECTION_ICONS.get(key, "sliders")
            item.setIcon(QIcon(section_icon(icon_name, self._icon_text, 18)))

    def _refresh_assistant_fields(self) -> None:
        provider = str(self.assistant_provider_selector.currentData() or "openai")
        official = OFFICIAL_BASE_URLS.get(provider)
        if provider == PROVIDER_GAPGPT:
            self.assistant_official_url_label.setText(
                "گپ جی‌پی‌تی با نشانی پایه و کلید سازگار با OpenAI وصل می‌شود."
            )
        elif provider == PROVIDER_COMPATIBLE:
            self.assistant_official_url_label.setText(
                "برای سرویس سازگار، نشانی پایه و کلید را وارد کنید."
            )
        elif official:
            self.assistant_official_url_label.setText(f"نشانی رسمی: {official}")
        self.assistant_gapgpt_url_input.setVisible(provider == PROVIDER_GAPGPT)
        self.assistant_compatible_url_input.setVisible(provider == PROVIDER_COMPATIBLE)
        if self._assistant is not None and self._assistant.has_key(self._profile_id, provider):
            self.assistant_key_status.setText("کلید این ارائه‌کننده ذخیره شده است.")
            self.assistant_key_input.setPlaceholderText("برای تغییر، کلید تازه را وارد کنید")
        else:
            self.assistant_key_status.setText("هنوز کلیدی برای این ارائه‌کننده ذخیره نشده است.")
            self.assistant_key_input.setPlaceholderText("کلید را وارد کنید")

    def _restore_assistant_guide(self) -> None:
        self.assistant_guide_input.setPlainText(DEFAULT_ASSISTANT_GUIDE)

    def _on_assistant_provider_changed(self, _index: int) -> None:
        if self._loading:
            self._refresh_assistant_fields()
            return
        provider = str(self.assistant_provider_selector.currentData() or "openai")
        current_model = self.assistant_model_input.text().strip()
        if current_model in DEFAULT_MODELS.values() or not current_model:
            self.assistant_model_input.setText(DEFAULT_MODELS[provider])
        self.assistant_key_input.clear()
        self._refresh_assistant_fields()
        self._mark_dirty()

    def _save_assistant_key(self) -> None:
        if self._assistant is None:
            return
        key = self.assistant_key_input.text().strip()
        if not key:
            return
        provider = str(self.assistant_provider_selector.currentData() or "openai")
        self._assistant.save_key(self._profile_id, provider, key)
        self.assistant_key_input.clear()
        self._refresh_assistant_fields()

    def _clear_assistant_key(self) -> None:
        if self._assistant is None:
            return
        provider = str(self.assistant_provider_selector.currentData() or "openai")
        self._assistant.clear_key(self._profile_id, provider)
        self.assistant_key_input.clear()
        self._refresh_assistant_fields()
        set_status(self.status_label, "کلید این ارائه‌کننده حذف شد.", "success")

    def _test_assistant_connection(self) -> None:
        if self._assistant is None:
            return
        try:
            snapshot = self._collect()
            self._preferences.save_snapshot(self._profile_id, snapshot)
            self._save_assistant_key()
            message = self._assistant.test_connection(self._profile_id)
        except (PreferenceValidationError, AssistantValidationError, ValueError) as exc:
            set_status(self.assistant_test_status, str(exc), "error")
            return
        set_status(self.assistant_test_status, message, "success")
        self.preferences_changed.emit()

    def _backup_form(self) -> QWidget:
        if self._backup is None:
            return self._note_page("سرویس پشتیبان در این نشست در دسترس نیست.")
        directory_row = QWidget()
        directory_layout = QHBoxLayout(directory_row)
        directory_layout.setContentsMargins(0, 0, 0, 0)
        directory_layout.setSpacing(8)
        self.backup_directory_input.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        directory_layout.addWidget(self.backup_directory_input, 1)
        directory_layout.addWidget(self.backup_browse_button)
        actions = QWidget()
        actions_layout = FlowLayout(spacing=8)
        actions.setLayout(actions_layout)
        for button in (
            self.backup_save_button,
            self.backup_now_button,
            self.backup_restore_button,
        ):
            wrap_button(button)
            actions_layout.addWidget(button)
        note = QLabel("پشتیبان با API خود SQLite تهیه می‌شود و رونوشت فایل WAL کافی نیست.")
        note.setObjectName("MutedText")
        self._prefer_single_line(note)
        return self._form(
            note,
            self._labeled("پوشه پشتیبان", directory_row),
            self._labeled("تعداد نگهداری", self.backup_retention_spin),
            self.backup_schedule_checkbox,
            self._labeled("فاصله زمان‌بندی (ساعت)", self.backup_interval_spin),
            actions,
            self.backup_history,
        )

    def _security_form(self) -> QWidget:
        if self._lock is None:
            return self._note_page("سرویس قفل در این نشست در دسترس نیست.")
        for button in (
            self.lock_enable_button,
            self.lock_change_button,
            self.lock_disable_button,
            self.lock_now_button,
        ):
            wrap_button(button)
        return self._form(
            self.encryption_note,
            self.lock_status_label,
            self._labeled("گذرواژه جدید برای فعال‌سازی", self.lock_enable_password_input),
            self._labeled("تکرار گذرواژه فعال‌سازی", self.lock_enable_confirm_input),
            self.lock_enable_button,
            self._labeled("گذرواژه فعلی", self.lock_current_password_input),
            self._labeled("گذرواژه جدید", self.lock_new_password_input),
            self._labeled("تکرار گذرواژه جدید", self.lock_new_confirm_input),
            self.lock_change_button,
            self._labeled("گذرواژه فعلی برای غیرفعال‌سازی", self.lock_disable_password_input),
            self.lock_disable_button,
            self.lock_now_button,
            self._labeled("قفل پس از بی‌کاری (دقیقه)", self.idle_lock_spin),
        )

    def _data_form(self) -> QWidget:
        return self._note_page(
            "خروجی و ورود تنظیمات فقط ترجیحات همین پروفایل را جابه‌جا می‌کند و داده شخصی ندارد."
        )

    def _form(self, *widgets: QWidget) -> QWidget:
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(8)
        for widget in widgets:
            layout.addWidget(widget)
        layout.addStretch(1)
        return host

    def _labeled(self, label: str, widget: QWidget) -> QWidget:
        host = QWidget()
        layout = FlowLayout(spacing=8)
        host.setLayout(layout)
        caption = QLabel(label)
        self._prefer_single_line(caption)
        layout.addWidget(caption)
        layout.addWidget(widget)
        return host

    def _note_page(self, text: str) -> QWidget:
        label = QLabel(text)
        label.setObjectName("MutedText")
        self._prefer_single_line(label)
        return self._form(label)

    def _about_page(self) -> QWidget:
        """Show product identity and public contact links."""
        hero = QFrame()
        hero.setObjectName("AboutHero")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(14, 14, 14, 14)
        hero_layout.setSpacing(12)
        self.about_logo = QLabel()
        self.about_logo.setObjectName("AboutLogo")
        self.about_logo.setPixmap(load_brand_pixmap(72))
        self.about_logo.setFixedSize(72, 72)
        self.about_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.about_logo.setAccessibleName("نشان کارا")
        identity = QVBoxLayout()
        identity.setContentsMargins(0, 0, 0, 0)
        identity.setSpacing(4)
        self.about_name = QLabel(PRODUCT_NAME)
        self.about_name.setObjectName("AboutTitle")
        self.about_name.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignVCenter
        )
        self.about_version = QLabel(version_label())
        self.about_version.setObjectName("AboutVersion")
        self.about_version.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignVCenter
        )
        self.about_tagline = QLabel(PRODUCT_TAGLINE)
        self.about_tagline.setObjectName("MutedText")
        self.about_tagline.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignVCenter
        )
        identity.addWidget(self.about_name)
        identity.addWidget(self.about_version)
        identity.addWidget(self.about_tagline)
        hero_layout.addWidget(self.about_logo, 0, Qt.AlignmentFlag.AlignTop)
        hero_layout.addLayout(identity, 1)

        summary = QLabel(PRODUCT_SUMMARY)
        summary.setObjectName("MutedText")
        summary.setWordWrap(True)
        summary.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignTop
        )

        contact = QFrame()
        contact.setObjectName("AboutContactCard")
        contact_layout = QVBoxLayout(contact)
        contact_layout.setContentsMargins(14, 14, 14, 14)
        contact_layout.setSpacing(10)
        contact_title = QLabel("ارتباط و پیشنهاد")
        contact_title.setObjectName("WidgetHeading")
        contact_title.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignVCenter
        )
        contact_hint = QLabel(
            "برای گزارش مشکل، پیشنهاد یا پرسش از مخزن، ایشیو یا رایانامه استفاده کنید."
        )
        contact_hint.setObjectName("MutedText")
        contact_hint.setWordWrap(True)
        contact_hint.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignTop
        )
        self.about_repo_value = self._about_value("AboutRepoValue", REPOSITORY_URL)
        self.about_issues_value = self._about_value("AboutIssuesValue", ISSUES_URL)
        self.about_email_value = self._about_value("AboutEmailValue", CONTACT_EMAIL)
        self.about_open_repo_button = QPushButton("باز کردن مخزن")
        self.about_open_repo_button.setObjectName("AboutOpenRepoButton")
        self.about_open_repo_button.setAccessibleName("باز کردن مخزن کارا در گیتهاب")
        self.about_open_issues_button = QPushButton("باز کردن ایشیو")
        self.about_open_issues_button.setObjectName("AboutOpenIssuesButton")
        self.about_open_issues_button.setAccessibleName("باز کردن ایشیوهای کارا در گیتهاب")
        self.about_mail_button = QPushButton("ارسال رایانامه")
        self.about_mail_button.setObjectName("AboutMailButton")
        self.about_mail_button.setAccessibleName("ارسال رایانامه به کارا")
        self.about_copy_email_button = QPushButton("رونوشت رایانامه")
        self.about_copy_email_button.setObjectName("AboutCopyEmailButton")
        self.about_copy_email_button.setAccessibleName("رونوشت رایانامه کارا")
        self.about_open_repo_button.clicked.connect(self._open_about_repository)
        self.about_open_issues_button.clicked.connect(self._open_about_issues)
        self.about_mail_button.clicked.connect(self._open_about_mail)
        self.about_copy_email_button.clicked.connect(self._copy_about_email)
        contact_layout.addWidget(contact_title)
        contact_layout.addWidget(contact_hint)
        contact_layout.addWidget(
            self._about_row("مخزن", self.about_repo_value, self.about_open_repo_button)
        )
        contact_layout.addWidget(
            self._about_row("ایشیو", self.about_issues_value, self.about_open_issues_button)
        )
        contact_layout.addWidget(
            self._about_row(
                "رایانامه",
                self.about_email_value,
                self.about_mail_button,
                self.about_copy_email_button,
            )
        )
        return self._form(hero, summary, contact)

    def _about_value(self, object_name: str, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName(object_name)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        label.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        label.setWordWrap(True)
        return label

    def _about_row(self, caption: str, value: QLabel, *buttons: QPushButton) -> QWidget:
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        label = QLabel(caption)
        self._prefer_single_line(label)
        label.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignVCenter
        )
        actions = FlowLayout(spacing=8)
        for button in buttons:
            wrap_button(button)
            actions.addWidget(button)
        layout.addWidget(label)
        layout.addWidget(value)
        layout.addLayout(actions)
        return host

    def _open_about_repository(self) -> None:
        self._open_about_url(REPOSITORY_URL, "مخزن کارا باز نشد.")

    def _open_about_issues(self) -> None:
        self._open_about_url(ISSUES_URL, "صفحه ایشیو باز نشد.")

    def _open_about_mail(self) -> None:
        self._open_about_url(MAILTO_URL, "برنامه رایانامه باز نشد.")

    def _open_about_url(self, url: str, error_text: str) -> None:
        if QDesktopServices.openUrl(QUrl(url)):
            return
        set_status(self.status_label, error_text, "error")

    def _copy_about_email(self) -> None:
        clipboard = QApplication.clipboard()
        if clipboard is None:
            set_status(self.status_label, "رونوشت رایانامه انجام نشد.", "error")
            return
        clipboard.setText(CONTACT_EMAIL)
        set_status(self.status_label, "رایانامه رونوشت شد.", "success")

    def _prefer_single_line(self, label: QLabel) -> None:
        """Keep a settings label on one line whenever the current width allows it."""
        label.setWordWrap(False)
        self._single_line_labels.append(label)

    def _fit_single_line_labels(self) -> None:
        """Wrap a settings label only when it cannot fit on one line."""
        for label in self._single_line_labels:
            text = label.text()
            if not text:
                label.setWordWrap(False)
                continue
            needed = label.fontMetrics().horizontalAdvance(text) + 12
            available = label.width()
            parent = label.parentWidget()
            if available <= 1 and parent is not None:
                available = parent.width()
            label.setWordWrap(available > 1 and needed > available)

    def _filter_sections(self, query: str) -> None:
        needle = query.strip()
        for index in range(self.section_list.count()):
            item = self.section_list.item(index)
            key = item.data(Qt.ItemDataRole.UserRole)
            haystack = item.text()
            if isinstance(key, str):
                haystack = f"{haystack} {_SECTION_KEYWORDS.get(key, '')}"
            item.setHidden(bool(needle) and needle not in haystack)

    def _current_section(self) -> str:
        item = self.section_list.currentItem()
        key = item.data(Qt.ItemDataRole.UserRole) if item is not None else "general"
        return key if isinstance(key, str) else "general"

    def _collect(self) -> PreferenceSet:
        current = self._preferences.load(self._profile_id)
        columns = tuple(key for key, checkbox in self.column_checks.items() if checkbox.isChecked())
        shortcuts: dict[str, str] = {}
        for row, action in enumerate(DEFAULT_SHORTCUTS):
            item = self.shortcut_table.item(row, 1)
            sequence = item.text() if item is not None else action.default_sequence
            shortcuts[action.key] = validate_sequence(sequence)
        mapping = current.to_mapping()
        mapping.update(
            {
                "general.confirm_destructive": self.confirm_checkbox.isChecked(),
                "general.startup_enabled": self.startup_checkbox.isChecked(),
                "general.close_to_tray": self.close_to_tray_checkbox.isChecked(),
                "general.minimize_to_tray": self.minimize_to_tray_checkbox.isChecked(),
                "appearance.theme": current.theme,
                "appearance.accent": self.accent_input.text().strip().upper(),
                "appearance.background": self.background_input.text().strip().upper(),
                "appearance.font_size": self.font_size_spin.value(),
                "appearance.density": str(self.density_selector.currentData()),
                "appearance.radius": self.radius_spin.value(),
                "appearance.sidebar_width": self.sidebar_spin.value(),
                "appearance.animations": self.animations_checkbox.isChecked(),
                "clock.use_24_hour": self.clock_24_checkbox.isChecked(),
                "clock.show_seconds": self.clock_seconds_checkbox.isChecked(),
                "clock.persian_numerals": self.clock_persian_checkbox.isChecked(),
                "clock.timezone": self.timezone_input.text().strip(),
                "shell.floating_clock_always_on_top": (
                    self.floating_clock_on_top_checkbox.isChecked()
                ),
                "shell.floating_clock_opacity": self.floating_clock_opacity_spin.value(),
                "contacts.page_size": self.page_size_spin.value(),
                "contacts.visible_columns": list(columns),
                "contacts.match_phone": self.match_phone_checkbox.isChecked(),
                "contacts.match_email": self.match_email_checkbox.isChecked(),
                "contacts.match_name_organization": self.match_name_checkbox.isChecked(),
                "notes.layout_mode": str(self.notes_layout_selector.currentData()),
                "notes.autosave_enabled": self.autosave_checkbox.isChecked(),
                "notes.autosave_ms": self.autosave_spin.value(),
                "reminders.notify_default": self.notify_default_checkbox.isChecked(),
                "reminders.activity_retention_days": self.retention_spin.value(),
                "notifications.prefer_in_app": self.prefer_in_app_checkbox.isChecked(),
                "notifications.engagement_enabled": self.engagement_checkbox.isChecked(),
                "notifications.engagement_per_hour": self.engagement_spin.value(),
                "assistant.enabled": self.assistant_enabled_checkbox.isChecked(),
                "assistant.provider": str(self.assistant_provider_selector.currentData()),
                "assistant.model": self.assistant_model_input.text().strip(),
                "assistant.gapgpt_base_url": self.assistant_gapgpt_url_input.text().strip(),
                "assistant.compatible_base_url": (
                    self.assistant_compatible_url_input.text().strip()
                ),
                "assistant.confirm_send": self.assistant_confirm_checkbox.isChecked(),
                "assistant.field_assist": self.assistant_field_checkbox.isChecked(),
                "assistant.guide": self.assistant_guide_input.toPlainText(),
                "shortcuts.bindings": shortcuts,
            }
        )
        return preference_set_from_mapping(mapping)

    def _save(self) -> None:
        try:
            snapshot = self._collect()
            self._preferences.save_snapshot(self._profile_id, snapshot)
            self._save_assistant_key()
        except (
            PreferenceValidationError,
            ShortcutValidationError,
            AssistantValidationError,
        ) as exc:
            set_status(self.status_label, str(exc), "error")
            return
        set_status(self.status_label, "تنظیمات ذخیره شد.", "success")
        self._dirty = False
        self.preferences_changed.emit()

    def _reset_section(self) -> None:
        section = self._current_section()
        if section in {"profiles", "data", "backup", "security", "about"}:
            set_status(self.status_label, "این بخش تنظیم قابل بازنشانی ندارد.", "warning")
            return
        if self.confirm_checkbox.isChecked() and not ask_confirm(
            self,
            "بازنشانی این بخش",
            "تنظیمات این بخش به پیش‌فرض بازگردد؟",
        ):
            return
        self._preferences.reset_section(self._profile_id, section)
        if section == "assistant" and self._assistant is not None:
            self._assistant.clear_all_keys(self._profile_id)
        self.reload()
        self.preferences_changed.emit()
        set_status(self.status_label, "این بخش به پیش‌فرض بازگشت.", "success")

    def _reset_all(self) -> None:
        if self.confirm_checkbox.isChecked() and not ask_delete(
            self,
            "بازنشانی همه تنظیمات",
            "همه تنظیمات این پروفایل به پیش‌فرض بازگردد؟",
            accept_text="بازنشانی",
        ):
            return
        self._preferences.reset_all(self._profile_id)
        if self._assistant is not None:
            self._assistant.clear_all_keys(self._profile_id)
        self.reload()
        self.preferences_changed.emit()
        set_status(self.status_label, "همه تنظیمات این پروفایل بازنشانی شد.", "success")

    def _export(self) -> None:
        path, _filter = QFileDialog.getSaveFileName(
            self, "خروجی تنظیمات", "kara-settings.json", "JSON (*.json)"
        )
        if not path:
            return
        target = Path(path)
        overwrite = False
        if target.exists():
            if not ask_confirm(
                self,
                "بازنویسی خروجی تنظیمات",
                "این فایل از قبل وجود دارد. جایگزین شود؟",
                accept_text="جایگزینی",
                reject_text="انصراف",
                kind=MessageKind.WARNING,
            ):
                return
            overwrite = True
        try:
            self._preferences.export_to_path(self._profile_id, target, overwrite=overwrite)
        except (OSError, PreferenceValidationError) as exc:
            show_warning(self, "خروجی تنظیمات", str(exc))
            return
        set_status(self.status_label, "خروجی تنظیمات ذخیره شد.", "success")

    def _import(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(self, "ورود تنظیمات", "", "JSON (*.json)")
        if not path:
            return
        try:
            self._preferences.import_from_path(self._profile_id, Path(path))
        except (OSError, PreferenceValidationError) as exc:
            show_warning(self, "ورود تنظیمات", str(exc))
            return
        self.reload()
        self.preferences_changed.emit()
        set_status(self.status_label, "تنظیمات وارد شد.", "success")

    def _reload_profiles(self) -> None:
        self.profile_selector.blockSignals(True)
        self.profile_selector.clear()
        for profile in self._profiles.list_active():
            self.profile_selector.addItem(profile.name, profile.id)
        index = self.profile_selector.findData(self._profile_id)
        self.profile_selector.setCurrentIndex(max(index, 0))
        self.profile_selector.blockSignals(False)

    def _create_profile(self) -> None:
        name, accepted = ask_text(self, "پروفایل جدید", "نام پروفایل:")
        if not accepted:
            return
        try:
            self._profiles.create(name)
        except (ProfileValidationError, ValueError) as exc:
            set_status(self.status_label, str(exc), "error")
            return
        self._reload_profiles()
        set_status(self.status_label, "پروفایل جدید ساخته شد.", "success")

    def _rename_profile(self) -> None:
        profile_id = self.profile_selector.currentData()
        if not isinstance(profile_id, str):
            return
        name, accepted = ask_text(self, "تغییر نام پروفایل", "نام جدید:")
        if not accepted:
            return
        try:
            renamed = self._profiles.rename(profile_id, name)
        except (ProfileValidationError, ValueError) as exc:
            set_status(self.status_label, str(exc), "error")
            return
        if renamed is None:
            set_status(self.status_label, "پروفایل پیدا نشد.", "warning")
            return
        self._reload_profiles()
        set_status(self.status_label, "نام پروفایل تغییر کرد.", "success")

    def _deactivate_profile(self) -> None:
        profile_id = self.profile_selector.currentData()
        if not isinstance(profile_id, str):
            return
        if self.confirm_checkbox.isChecked() and not ask_delete(
            self,
            "غیرفعال کردن پروفایل",
            "این پروفایل غیرفعال شود؟ داده‌ها حذف نمی‌شوند.",
            accept_text="غیرفعال کردن",
        ):
            return
        try:
            self._profiles.deactivate(profile_id)
        except ValueError as exc:
            set_status(self.status_label, str(exc), "error")
            return
        if profile_id == self._profile_id:
            remaining = self._profiles.list_active()
            if remaining:
                self.profile_changed.emit(remaining[0].id)
                return
        self._reload_profiles()

    def _switch_profile(self) -> None:
        profile_id = self.profile_selector.currentData()
        if isinstance(profile_id, str) and profile_id != self._profile_id:
            self.profile_changed.emit(profile_id)

    def _reload_backup(self) -> None:
        if self._backup is None:
            return
        settings = self._backup.load_settings()
        self.backup_directory_input.setText(settings.directory)
        self.backup_retention_spin.setValue(settings.retention_count)
        self.backup_schedule_checkbox.setChecked(settings.schedule_enabled)
        self.backup_interval_spin.setValue(settings.interval_hours)
        rows = self._backup.list_history()
        persian_numerals = self._preferences.load(self._profile_id).clock_persian_numerals
        self.backup_history.setRowCount(len(rows))
        for index, row in enumerate(rows):
            when = format_local_due(
                row.created_at_utc,
                system_timezone_id(),
                persian_numerals=persian_numerals,
            )
            self.backup_history.setItem(index, 0, self._backup_history_item(when, row.path))
            self.backup_history.setItem(
                index,
                1,
                self._backup_history_item(_BACKUP_KIND_LABELS.get(row.kind, row.kind), row.path),
            )
            self.backup_history.setItem(
                index,
                2,
                self._backup_history_item(
                    _BACKUP_STATUS_LABELS.get(row.status, row.status), row.path
                ),
            )
            self.backup_history.setItem(
                index,
                3,
                self._backup_history_item(
                    _format_backup_size(row.size_bytes, persian_numerals), row.path
                ),
            )

    def note_scheduled_backup_failure(self) -> None:
        """Show a non-sensitive scheduled-backup failure on the settings status line."""
        set_status(
            self.status_label,
            "پشتیبان زمان‌بندی‌شده انجام نشد. پوشه پشتیبان و فضای دیسک را بررسی کنید.",
            "error",
        )

    def _reload_security(self) -> None:
        if self._lock is None:
            return
        _decision, reason = self._lock.encryption_status()
        self.encryption_note.setText(reason)
        enabled = self._lock.is_enabled()
        status = "قفل برنامه فعال است." if enabled else "قفل برنامه خاموش است."
        self.lock_status_label.setText(status)
        self.idle_lock_spin.setValue(self._lock.idle_lock_minutes())
        for field in (
            self.lock_enable_password_input,
            self.lock_enable_confirm_input,
            self.lock_current_password_input,
            self.lock_new_password_input,
            self.lock_new_confirm_input,
            self.lock_disable_password_input,
        ):
            field.clear()
        self.lock_enable_button.setEnabled(not enabled)
        self.lock_enable_password_input.setEnabled(not enabled)
        self.lock_enable_confirm_input.setEnabled(not enabled)
        for widget in (
            self.lock_change_button,
            self.lock_disable_button,
            self.lock_now_button,
            self.lock_current_password_input,
            self.lock_new_password_input,
            self.lock_new_confirm_input,
            self.lock_disable_password_input,
        ):
            widget.setEnabled(enabled)

    def _browse_backup_directory(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "پوشه پشتیبان")
        if path:
            self.backup_directory_input.setText(path)

    def _save_backup_settings(self) -> None:
        if self._backup is None:
            return
        try:
            current = self._backup.load_settings()
            self._backup.save_settings(
                BackupSettings(
                    directory=self.backup_directory_input.text().strip(),
                    retention_count=self.backup_retention_spin.value(),
                    schedule_enabled=self.backup_schedule_checkbox.isChecked(),
                    interval_hours=self.backup_interval_spin.value(),
                    last_scheduled_utc=current.last_scheduled_utc,
                )
            )
        except (BackupValidationError, OSError) as exc:
            set_status(self.status_label, str(exc), "error")
            return
        self._reload_backup()
        set_status(self.status_label, "تنظیم پشتیبان ذخیره شد.", "success")

    def _create_backup_now(self) -> None:
        if self._backup is None:
            return
        try:
            report = self._backup.create_backup(kind="manual")
        except (BackupValidationError, OSError) as exc:
            set_status(self.status_label, str(exc), "error")
            return
        self._reload_backup()
        set_status(self.status_label, f"{report.message} {report.path.name}", "success")

    def _backup_history_item(self, text: str, path: str) -> QTableWidgetItem:
        """Create a selectable, read-only history cell that remembers the backup path."""
        item = QTableWidgetItem(text)
        item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        item.setData(Qt.ItemDataRole.UserRole, path)
        return item

    def selected_backup_path(self) -> str:
        """Return the path of the backup currently selected in the history list."""
        row = self.backup_history.currentRow()
        if row < 0:
            selected_rows = self.backup_history.selectionModel().selectedRows()
            if selected_rows:
                row = selected_rows[0].row()
            else:
                selected = self.backup_history.selectedItems()
                if not selected:
                    return ""
                row = selected[0].row()
        item = self.backup_history.item(row, 0)
        if item is None:
            return ""
        path = item.data(Qt.ItemDataRole.UserRole)
        return path if isinstance(path, str) else ""

    def _request_restore(self) -> None:
        path = self.selected_backup_path()
        if not path:
            path, _filter = QFileDialog.getOpenFileName(
                self, "انتخاب فایل پشتیبان", "", "SQLite (*.sqlite3);;همه فایل‌ها (*.*)"
            )
        if not path or self._backup is None:
            return
        if not Path(path).is_file():
            show_warning(self, "بازیابی", "فایل پشتیبان انتخاب‌شده در دسترس نیست.")
            return
        try:
            report = self._backup.inspect(Path(path))
        except BackupValidationError as exc:
            show_warning(self, "بازیابی", str(exc))
            return
        if not ask_confirm(
            self,
            "تأیید بازیابی",
            (
                "بازیابی پایگاه فعلی را جایگزین می‌کند. ابتدا یک پشتیبان بازیابی ساخته می‌شود.\n"
                f"نسخه طرح: {report.schema_revision}"
            ),
            kind=MessageKind.WARNING,
        ):
            return
        self.restore_requested.emit(path)

    def _enable_lock(self) -> None:
        if self._lock is None:
            return
        password = self.lock_enable_password_input.text()
        if password != self.lock_enable_confirm_input.text():
            set_status(self.status_label, "تکرار گذرواژه یکسان نیست.", "warning")
            return
        try:
            recovery = self._lock.enable(password)
            self._lock.set_idle_lock_minutes(self.idle_lock_spin.value())
        except LockValidationError as exc:
            set_status(self.status_label, str(exc), "error")
            return
        self._reload_security()
        show_info(
            self,
            "کد بازیابی",
            "این کد را در جای امن نگه دارید. فقط همین یک بار نمایش داده می‌شود:\n" + recovery,
        )
        set_status(self.status_label, "قفل برنامه فعال شد.", "success")

    def _change_lock_password(self) -> None:
        if self._lock is None:
            return
        try:
            if self.lock_new_password_input.text() != self.lock_new_confirm_input.text():
                set_status(self.status_label, "تکرار گذرواژه جدید یکسان نیست.", "warning")
                return
            self._lock.change_password(
                self.lock_current_password_input.text(),
                self.lock_new_password_input.text(),
            )
        except (LockValidationError, LockoutError) as exc:
            set_status(self.status_label, str(exc), "error")
            return
        self._reload_security()
        set_status(self.status_label, "گذرواژه قفل تغییر کرد.", "success")

    def _disable_lock(self) -> None:
        if self._lock is None:
            return
        if self.confirm_checkbox.isChecked() and not ask_delete(
            self,
            "غیرفعال کردن قفل",
            "قفل برنامه غیرفعال شود؟",
            accept_text="غیرفعال کردن",
        ):
            return
        try:
            self._lock.disable(self.lock_disable_password_input.text())
        except (LockValidationError, LockoutError) as exc:
            set_status(self.status_label, str(exc), "error")
            return
        self._reload_security()
        set_status(self.status_label, "قفل برنامه غیرفعال شد.", "success")

    def _save_idle_lock(self) -> None:
        if self._lock is None:
            return
        try:
            self._lock.set_idle_lock_minutes(self.idle_lock_spin.value())
        except LockValidationError as exc:
            set_status(self.status_label, str(exc), "error")
            return


def _format_backup_size(size_bytes: int, persian_numerals: bool) -> str:
    """Return a short human-readable backup size."""
    if size_bytes < 1024:
        text = f"{size_bytes} بایت"
    elif size_bytes < 1024 * 1024:
        text = f"{size_bytes / 1024:.1f} کیلوبایت"
    else:
        text = f"{size_bytes / (1024 * 1024):.1f} مگابایت"
    if persian_numerals:
        return text.translate(str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫"))
    return text
