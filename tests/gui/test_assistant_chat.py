"""Assistant launcher, session confirmation, and field-assist button coverage."""

from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication, QMenu, QPushButton, QWidget

from kara.application.assistant.service import AssistantService
from kara.application.contacts.service import ContactService
from kara.application.notes.service import NoteService
from kara.application.preferences.service import PreferenceService
from kara.application.profiles.service import ProfileService
from kara.infrastructure.assistant.secrets import MemorySecretStore
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.repositories.profiles import ProfileRepository
from kara.presentation.assistant.fields import apply_assistant_menu_style
from kara.presentation.contacts.form import ContactFormDialog
from kara.presentation.design_system import DARK_TOKENS, ThemeManager, ThemeMode
from kara.presentation.main_window import MainWindow
from kara.presentation.reminders.form import ReminderFormDialog


class _FakeTransport:
    def request(self, method, url, headers, body, timeout):
        del method, url, headers, body, timeout
        return 200, b'{"choices":[{"message":{"content":"OK"}}]}'


def _window(qtbot, tmp_path: Path):
    engine = create_database_engine(tmp_path / "assistant-chat.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
    preferences = PreferenceService(sessions, recovery_dir=tmp_path / "recovery")
    secrets = MemorySecretStore()
    assistant = AssistantService(
        preferences,
        secrets,
        _FakeTransport(),
        allow_local_http=True,
    )
    settings = QSettings(str(tmp_path / "assistant-chat.ini"), QSettings.Format.IniFormat)
    window = MainWindow(
        settings=settings,
        active_profile_id=profile.id,
        contact_service=ContactService(sessions),
        note_service=NoteService(sessions),
        preference_service=preferences,
        profile_service=ProfileService(sessions),
        assistant_service=assistant,
    )
    qtbot.addWidget(window)
    return engine, window, preferences, assistant, profile.id, sessions


def test_sidebar_launcher_opens_assistant_chat(qtbot, tmp_path: Path) -> None:
    engine, window, _preferences, _assistant, _profile_id, _sessions = _window(qtbot, tmp_path)
    try:
        window.show()
        qtbot.waitExposed(window)
        qtbot.mouseClick(window.sidebar.assistant_launcher, Qt.MouseButton.LeftButton)
        assert window.current_section == "assistant"
        assert window.assistant_page is not None
        assert window.assistant_page.isVisible()
    finally:
        window.close()
        engine.dispose()


def test_send_confirmation_is_asked_once_per_app_entry(qtbot, tmp_path: Path, monkeypatch) -> None:
    engine, window, preferences, assistant, profile_id, _sessions = _window(qtbot, tmp_path)
    calls = {"count": 0}

    def _confirm(*_arguments, **_keywords):
        calls["count"] += 1
        return True

    monkeypatch.setattr("kara.presentation.assistant.controller.ask_confirm", _confirm)
    try:
        assistant.save_key(profile_id, "openai", "secret-key")
        preferences.set_value(profile_id, "assistant.enabled", True)
        preferences.set_value(profile_id, "assistant.confirm_send", True)
        qtbot.mouseClick(window.sidebar.assistant_launcher, Qt.MouseButton.LeftButton)
        assert window.assistant_page is not None
        window.assistant_page.input.setPlainText("سلام")
        window.assistant_page.send_button.click()
        qtbot.waitUntil(
            lambda: "دستیار:" in window.assistant_page.transcript_text(),
            timeout=5000,
        )
        window.assistant_page.input.setPlainText("دوباره")
        window.assistant_page.send_button.click()
        qtbot.waitUntil(
            lambda: window.assistant_page.transcript_text().count("دستیار:") >= 2,
            timeout=5000,
        )
        assert calls["count"] == 1
    finally:
        window.close()
        engine.dispose()


def test_contact_form_shows_compact_assistant_field_buttons(qtbot, tmp_path: Path) -> None:
    engine, window, preferences, assistant, profile_id, _sessions = _window(qtbot, tmp_path)
    try:
        assistant.save_key(profile_id, "openai", "secret-key")
        preferences.set_value(profile_id, "assistant.enabled", True)
        preferences.set_value(profile_id, "assistant.field_assist", True)
        dialog = ContactFormDialog([], parent=window)
        qtbot.addWidget(dialog)
        dialog.show()
        qtbot.waitExposed(dialog)
        buttons = dialog.findChildren(QPushButton, "AssistantFieldButton")
        assert buttons
        for button in buttons:
            assert button.text() == ""
            assert button.width() <= 36
            assert button.height() <= 36
            assert button.parentWidget() is not None
            assert button.parentWidget().objectName() == "AssistantFieldHost"
            assert button.toolTip()
        hosts = dialog.findChildren(QWidget, "AssistantFieldHost")
        assert hosts
        first_name = dialog.first_name_input
        assert first_name.parentWidget() is not None
        assert first_name.parentWidget().objectName() == "AssistantFieldHost"
    finally:
        window.close()
        engine.dispose()


def test_reminder_form_skips_assistant_stars_on_timezone_and_repeat(qtbot, tmp_path: Path) -> None:
    engine, window, preferences, assistant, profile_id, _sessions = _window(qtbot, tmp_path)
    try:
        assistant.save_key(profile_id, "openai", "secret-key")
        preferences.set_value(profile_id, "assistant.enabled", True)
        preferences.set_value(profile_id, "assistant.field_assist", True)
        dialog = ReminderFormDialog(parent=window)
        qtbot.addWidget(dialog)
        dialog.show()
        qtbot.waitExposed(dialog)
        assert dialog.title_input.parentWidget() is not None
        assert dialog.title_input.parentWidget().objectName() == "AssistantFieldHost"
        timezone_parent = dialog.timezone_selector.parentWidget()
        interval_parent = dialog.interval_spin.parentWidget()
        frequency_parent = dialog.frequency_selector.parentWidget()
        assert timezone_parent is None or timezone_parent.objectName() != "AssistantFieldHost"
        assert interval_parent is None or interval_parent.objectName() != "AssistantFieldHost"
        assert frequency_parent is None or frequency_parent.objectName() != "AssistantFieldHost"
        timezone_edit = dialog.timezone_selector.lineEdit()
        if timezone_edit is not None:
            host = timezone_edit.parentWidget()
            assert host is None or host.objectName() != "AssistantFieldHost"
    finally:
        window.close()
        engine.dispose()


def test_assistant_field_menu_stays_readable_in_dark_theme(qtbot) -> None:
    application = QApplication.instance()
    assert isinstance(application, QApplication)
    manager = ThemeManager(application, "Segoe UI")
    manager.apply(ThemeMode.DARK)
    menu = QMenu()
    qtbot.addWidget(menu)
    menu.addAction("پیشنهاد متن")
    apply_assistant_menu_style(menu)
    assert menu.objectName() == "AssistantFieldMenu"
    assert DARK_TOKENS.surface.lower() in menu.styleSheet().lower()
    assert DARK_TOKENS.text.lower() in menu.styleSheet().lower()
    assert menu.palette().color(menu.foregroundRole()).name().lower() == DARK_TOKENS.text.lower()
