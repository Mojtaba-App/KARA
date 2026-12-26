"""Settings icons and assistant workspace coverage."""

from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QFrame

from kara.application.assistant.service import AssistantService
from kara.application.notes.service import NoteService
from kara.application.preferences.service import PreferenceService
from kara.application.profiles.service import ProfileService
from kara.domain.assistant import DEFAULT_ASSISTANT_GUIDE
from kara.infrastructure.assistant.secrets import MemorySecretStore
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.repositories.profiles import ProfileRepository
from kara.presentation.main_window import MainWindow


class _FakeTransport:
    def request(self, method, url, headers, body, timeout):
        del method, url, headers, body, timeout
        return 200, b'{"choices":[{"message":{"content":"OK"}}]}'


def _window(qtbot, tmp_path: Path):
    engine = create_database_engine(tmp_path / "assistant.sqlite3")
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
    settings = QSettings(str(tmp_path / "assistant.ini"), QSettings.Format.IniFormat)
    window = MainWindow(
        settings=settings,
        active_profile_id=profile.id,
        note_service=NoteService(sessions),
        preference_service=preferences,
        profile_service=ProfileService(sessions),
        assistant_service=assistant,
    )
    qtbot.addWidget(window)
    return engine, window, preferences, assistant, profile.id


def test_settings_sections_show_related_icons_and_assistant_form(qtbot, tmp_path: Path) -> None:
    engine, window, preferences, assistant, profile_id = _window(qtbot, tmp_path)
    try:
        assert window.settings_page is not None
        qtbot.mouseClick(window.sidebar.button_for("settings"), Qt.MouseButton.LeftButton)
        page = window.settings_page
        for index in range(page.section_list.count()):
            item = page.section_list.item(index)
            assert item is not None
            assert not item.icon().isNull()
        page.search_input.setText("گپ جی")
        visible = [
            page.section_list.item(index).text()
            for index in range(page.section_list.count())
            if not page.section_list.item(index).isHidden()
        ]
        assert visible == ["دستیار هوشمند"]
        page.search_input.clear()
        for index in range(page.section_list.count()):
            item = page.section_list.item(index)
            if item is not None and item.data(Qt.ItemDataRole.UserRole) == "assistant":
                page.section_list.setCurrentRow(index)
                break
        assert page.section_title.text() == "دستیار هوشمند"
        page.assistant_enabled_checkbox.setChecked(True)
        page.assistant_provider_selector.setCurrentIndex(
            page.assistant_provider_selector.findData("gapgpt")
        )
        page.assistant_gapgpt_url_input.setText("https://api.gapgpt.ir/v1")
        page.assistant_key_input.setText("gap-secret")
        page.save_button.click()
        snapshot = preferences.load(profile_id)
        assert snapshot.assistant_enabled is True
        assert snapshot.assistant_provider == "gapgpt"
        assert assistant.has_key(profile_id, "gapgpt")
        exported = preferences.export_json(profile_id)
        assert "gap-secret" not in exported
        assert "راهنمای هوش مصنوعی" in page.assistant_guide_input.accessibleName()
        page.assistant_guide_input.setPlainText("فقط متن کوتاه را برگردان.")
        page.save_button.click()
        assert preferences.load(profile_id).assistant_guide == "فقط متن کوتاه را برگردان."
        page.assistant_restore_guide_button.click()
        assert page.assistant_guide_input.toPlainText() == DEFAULT_ASSISTANT_GUIDE
        page.assistant_test_button.click()
        assert "برقرار" in page.assistant_test_status.text()
        assert page.layoutDirection() is Qt.LayoutDirection.RightToLeft
    finally:
        window.close()
        engine.dispose()


def test_assistant_page_can_open_other_sections(qtbot, tmp_path: Path) -> None:
    engine, window, _preferences, assistant, profile_id = _window(qtbot, tmp_path)
    try:
        assistant.save_key(profile_id, "openai", "secret-key")
        _preferences.set_value(profile_id, "assistant.enabled", True)
        _preferences.set_value(profile_id, "assistant.confirm_send", False)
        qtbot.mouseClick(window.sidebar.button_for("assistant"), Qt.MouseButton.LeftButton)
        assert window.current_section == "assistant"
        assert window.assistant_page is not None
        window.assistant_page._section_buttons["notes"].click()
        assert window.current_section == "notes"
        window.sidebar.button_for("assistant").click()
        window.assistant_page.input.setPlainText("سلام")
        assert window.assistant_page.send_button.text() == ""
        assert window.assistant_page.send_button.accessibleName() == "ارسال"
        window.assistant_page.send_button.click()
        qtbot.waitUntil(
            lambda: "دستیار:" in window.assistant_page.transcript_text()
            or window.assistant_page.status_label.text() != "در حال دریافت پاسخ…",
            timeout=5000,
        )
        transcript = window.assistant_page.transcript_text()
        assert "دستیار:" in transcript, window.assistant_page.status_label.text()
        assert "شما: سلام" in transcript
        assert "/" in transcript
        assert window.assistant_page.history.widget() is not None
        assert window.assistant_page.findChild(QFrame, "AssistantTurnDivider") is not None
    finally:
        window.close()
        engine.dispose()
