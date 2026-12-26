"""Settings center, profile isolation, and preference application GUI tests."""

from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication

from kara.about import CONTACT_EMAIL, ISSUES_URL, MAILTO_URL, REPOSITORY_URL
from kara.application.contacts.service import ContactService
from kara.application.notes.service import NoteService
from kara.application.preferences.service import PreferenceService
from kara.application.profiles.service import ProfileService
from kara.application.reminders.service import ReminderService
from kara.domain.contacts import ContactDraft
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.repositories.profiles import ProfileRepository
from kara.infrastructure.platform.startup import MemoryStartupStore, WindowsStartupAdapter
from kara.presentation.main_window import MainWindow
from kara.presentation.settings.page import SettingsPage


def _wired_window(qtbot, tmp_path: Path):
    engine = create_database_engine(tmp_path / "settings-gui.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
    settings = QSettings(str(tmp_path / "settings-window.ini"), QSettings.Format.IniFormat)
    preferences = PreferenceService(sessions)
    profiles = ProfileService(sessions)
    window = MainWindow(
        settings=settings,
        contact_service=ContactService(sessions),
        active_profile_id=profile.id,
        note_service=NoteService(sessions),
        reminder_service=ReminderService(sessions),
        preference_service=preferences,
        profile_service=profiles,
        startup_adapter=WindowsStartupAdapter(MemoryStartupStore()),
    )
    qtbot.addWidget(window)
    return (engine, window, preferences, profiles, profile.id, ContactService(sessions))


def test_settings_page_saves_theme_and_sidebar_width(qtbot, tmp_path: Path) -> None:
    engine, window, preferences, _profiles, profile_id, _contacts = _wired_window(qtbot, tmp_path)
    try:
        assert window.settings_page is not None
        window.theme_selector.setCurrentIndex(window.theme_selector.findData("dark"))
        qtbot.mouseClick(window.sidebar.button_for("settings"), Qt.MouseButton.LeftButton)
        page = window.settings_page
        assert not hasattr(page, "theme_selector")
        page.sidebar_spin.setValue(260)
        page.save_button.click()
        assert preferences.load(profile_id).theme == "dark"
        assert preferences.load(profile_id).sidebar_width == 260
        assert window.sidebar.width() == 260
        assert window.theme_manager.mode.value == "dark"
        assert page.layoutDirection() is Qt.LayoutDirection.RightToLeft
        assert not page.save_button.icon().isNull()
        assert not page.export_button.icon().isNull()
        assert not page.import_button.icon().isNull()
        assert page.section_title.text() == "عمومی"
        assert page.section_title.alignment() & Qt.AlignmentFlag.AlignRight
        assert page.section_title.wordWrap() is False
        page.section_list.setCurrentRow(1)
        assert page.section_title.text() == "ظاهر"
    finally:
        window.close()
        engine.dispose()


def test_settings_page_stays_usable_after_compact_resize(qtbot, tmp_path: Path) -> None:
    engine, window, preferences, profiles, profile_id, _contacts = _wired_window(qtbot, tmp_path)
    try:
        page = SettingsPage(preferences, profiles, profile_id)
        qtbot.addWidget(page)
        page.show()
        page.resize(640, 520)
        assert page.search_input.isVisible()
        assert page.save_button.isVisible()
        assert page.section_list.isVisible()
        assert not page.reset_section_button.icon().isNull()
    finally:
        window.close()
        engine.dispose()


def test_settings_search_hides_unrelated_sections(qtbot, tmp_path: Path) -> None:
    engine, window, _preferences, _profiles, _profile_id, _contacts = _wired_window(qtbot, tmp_path)
    try:
        page = window.settings_page
        assert page is not None
        page.search_input.setText("میانبر")
        visible = [
            page.section_list.item(index).text()
            for index in range(page.section_list.count())
            if not page.section_list.item(index).isHidden()
        ]
        assert visible == ["میانبرها"]
        page.search_input.setText("قفل")
        security_visible = [
            page.section_list.item(index).text()
            for index in range(page.section_list.count())
            if not page.section_list.item(index).isHidden()
        ]
        assert security_visible == ["امنیت"]
        page.search_input.setText("رایانامه")
        about_visible = [
            page.section_list.item(index).text()
            for index in range(page.section_list.count())
            if not page.section_list.item(index).isHidden()
        ]
        assert about_visible == ["درباره"]
    finally:
        window.close()
        engine.dispose()


def test_about_section_shows_repository_issues_and_email(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    engine, window, _preferences, _profiles, _profile_id, _contacts = _wired_window(qtbot, tmp_path)
    opened: list[str] = []

    def fake_open(url) -> bool:
        opened.append(url.toString())
        return True

    monkeypatch.setattr(
        "kara.presentation.settings.page.QDesktopServices.openUrl",
        fake_open,
    )
    try:
        page = window.settings_page
        assert page is not None
        about_row = next(
            index
            for index in range(page.section_list.count())
            if page.section_list.item(index).text() == "درباره"
        )
        page.section_list.setCurrentRow(about_row)
        window.show()
        qtbot.waitExposed(window)
        window._select_section("settings")
        window.resize(960, 680)
        assert page.section_title.text() == "درباره"
        assert page.about_name.text() == "کارا"
        assert "0.1.0" in page.about_version.text()
        assert page.about_repo_value.text() == REPOSITORY_URL
        assert page.about_issues_value.text() == ISSUES_URL
        assert page.about_email_value.text() == CONTACT_EMAIL
        assert page.about_repo_value.layoutDirection() is Qt.LayoutDirection.LeftToRight
        assert page.about_email_value.layoutDirection() is Qt.LayoutDirection.LeftToRight
        assert not page.about_open_repo_button.icon().isNull()
        assert not page.about_open_issues_button.icon().isNull()
        assert not page.about_mail_button.icon().isNull()
        assert not page.about_copy_email_button.icon().isNull()
        page.about_open_repo_button.click()
        page.about_open_issues_button.click()
        page.about_mail_button.click()
        assert opened[:2] == [REPOSITORY_URL, ISSUES_URL]
        assert opened[2].startswith(f"mailto:{CONTACT_EMAIL}")
        assert "پیشنهاد" in opened[2] or "%D9%BE" in opened[2]
        assert MAILTO_URL.startswith(f"mailto:{CONTACT_EMAIL}")
        page.about_copy_email_button.click()
        clipboard = QApplication.clipboard()
        assert clipboard is not None
        assert clipboard.text() == CONTACT_EMAIL
        assert "رونوشت" in page.status_label.text()
        window.resize(720, 560)
        assert page.about_open_repo_button.isEnabled()
        assert page.about_copy_email_button.isEnabled()
        assert page.about_open_repo_button.text() == "باز کردن مخزن"
        assert page.about_copy_email_button.text() == "رونوشت رایانامه"
    finally:
        window.close()
        engine.dispose()


def test_switching_profiles_isolates_contacts_and_preferences(qtbot, tmp_path: Path) -> None:
    engine, window, preferences, profiles, first_id, contacts = _wired_window(qtbot, tmp_path)
    try:
        contacts.create(
            first_id, ContactDraft(first_name="Alpha", last_name="One", mobile_number="1")
        )
        preferences.set_value(first_id, "appearance.theme", "dark")
        second = profiles.create("خانه")
        contacts.create(
            second.id, ContactDraft(first_name="Beta", last_name="Two", mobile_number="2")
        )
        preferences.set_value(second.id, "appearance.theme", "light")
        window.switch_profile(second.id)
        assert window.contacts_page is not None
        window.contacts_page.refresh()

        def first_contact_name() -> str:
            item = window.contacts_page.table.item(0, 0)
            return item.text() if item is not None else ""

        qtbot.waitUntil(lambda: "Beta" in first_contact_name(), timeout=3000)
        assert window.theme_manager.mode.value == "light"
        window.switch_profile(first_id)
        window.contacts_page.refresh()
        qtbot.waitUntil(lambda: "Alpha" in first_contact_name(), timeout=3000)
        assert window.theme_manager.mode.value == "dark"
    finally:
        window.close()
        engine.dispose()


def test_settings_lock_fields_are_split_and_dashboard_theme_applies(qtbot, tmp_path: Path) -> None:
    engine, window, preferences, _profiles, profile_id, _contacts = _wired_window(qtbot, tmp_path)
    try:
        page = window.settings_page
        assert page is not None
        assert page.lock_enable_password_input is not page.lock_current_password_input
        assert page.lock_new_password_input is not page.lock_enable_confirm_input
        window.show()
        qtbot.waitExposed(window)
        qtbot.mouseClick(window.sidebar.button_for("contacts"), Qt.MouseButton.LeftButton)
        assert window.theme_selector is window.dashboard_page.theme_selector
        assert not window.dashboard_page.isVisible()
        window.theme_selector.setCurrentIndex(window.theme_selector.findData("dark"))
        assert window.theme_manager.mode.value == "dark"
        assert preferences.load(profile_id).theme == "dark"
        qtbot.mouseClick(window.sidebar.button_for("dashboard"), Qt.MouseButton.LeftButton)
        assert window.dashboard_page.isVisible()
        assert window.theme_selector.isVisible()
    finally:
        window.close()
        engine.dispose()


def test_leaving_settings_with_unsaved_changes_asks_first(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    engine, window, _preferences, _profiles, _profile_id, _contacts = _wired_window(qtbot, tmp_path)
    try:
        page = window.settings_page
        assert page is not None
        window._select_section("settings")
        page.sidebar_spin.setValue(page.sidebar_spin.value() + 8)
        assert page.has_unsaved_changes()
        monkeypatch.setattr(
            "kara.presentation.main_window.ask_confirm", lambda *_args, **_kwargs: False
        )
        window._select_section("dashboard")
        assert window.current_section == "settings"
        monkeypatch.setattr(
            "kara.presentation.main_window.ask_confirm", lambda *_args, **_kwargs: True
        )
        window._select_section("dashboard")
        assert window.current_section == "dashboard"
    finally:
        window.close()
        engine.dispose()
