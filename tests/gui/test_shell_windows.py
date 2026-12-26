"""Mini mode, quick note, floating clock, and close-to-tray lifecycle tests."""

from pathlib import Path

from PySide6.QtCore import QSettings

from kara.application.notes.service import NoteService
from kara.application.preferences.service import PreferenceService
from kara.application.profiles.service import ProfileService
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.repositories.profiles import ProfileRepository
from kara.infrastructure.platform.startup import MemoryStartupStore, WindowsStartupAdapter
from kara.infrastructure.platform.tray import TrayAdapter, TrayCapability
from kara.presentation.floating_clock import FloatingClockWindow
from kara.presentation.main_window import MainWindow
from kara.presentation.mini_mode import MiniModeWindow
from kara.presentation.quick_note import QuickNoteWindow


class UnavailableTray(TrayAdapter):
    """Tray double that reports the platform tray as unavailable."""

    def capability(self) -> TrayCapability:
        return TrayCapability(False, "tray unavailable in this test")

    def start(self, **_callbacks: object) -> bool:
        return False


def _settings(tmp_path: Path) -> QSettings:
    return QSettings(str(tmp_path / "shell.ini"), QSettings.Format.IniFormat)


def test_mini_mode_quick_note_and_floating_clock_open(qtbot, tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    mini = MiniModeWindow(settings)
    note = QuickNoteWindow(settings)
    clock = FloatingClockWindow(settings)
    qtbot.addWidget(mini)
    qtbot.addWidget(note)
    qtbot.addWidget(clock)
    mini.show()
    note.show()
    clock.show()

    assert mini.time_label.text()
    assert clock.time_label.text()
    assert clock.date_label.text()
    mini.set_summary("۲ یادآوری تا پایان امروز")
    assert mini.summary_label.text().startswith("۲")
    note.title_input.setText("یادداشت آزمایشی")
    assert not note.save_note()
    mini.prepare_shutdown()
    mini.close()
    note.prepare_shutdown()
    note.close()
    clock.close()
    assert settings.value("mini_mode/geometry") is not None
    assert settings.value("quick_note/geometry") is not None
    assert settings.value("floating_clock/geometry") is not None


def test_quick_note_close_asks_before_discarding_unsaved_text(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    window = QuickNoteWindow(_settings(tmp_path))
    qtbot.addWidget(window)
    window.show()
    window.body_input.setPlainText("متن ذخیره‌نشده")
    monkeypatch.setattr(
        "kara.presentation.quick_note.ask_unsaved_close",
        lambda *_args, **_kwargs: "cancel",
    )
    window.close()
    assert window.isVisible()
    monkeypatch.setattr(
        "kara.presentation.quick_note.ask_unsaved_close",
        lambda *_args, **_kwargs: "discard",
    )
    window.close()
    assert not window.isVisible()


def test_quick_note_saves_into_the_active_profile(qtbot, tmp_path: Path) -> None:
    engine = create_database_engine(tmp_path / "quick-note.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
    service = NoteService(sessions)
    window = QuickNoteWindow(_settings(tmp_path), note_service=service, profile_id=profile.id)
    qtbot.addWidget(window)
    try:
        window.title_input.setText("خرید")
        window.body_input.setPlainText("نان\nشیر")
        assert window.save_note()
        notes = service.list_notes(profile.id)
        assert notes[0].title == "خرید"
        assert "نان" in notes[0].body_plain
        assert "شیر" in notes[0].body_plain
    finally:
        engine.dispose()


def test_close_to_tray_hides_window_when_tray_is_supported(qtbot, tmp_path: Path) -> None:
    engine = create_database_engine(tmp_path / "tray.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
    preferences = PreferenceService(sessions)
    preferences.set_value(profile.id, "general.close_to_tray", True)
    tray = TrayAdapter()
    window = MainWindow(
        settings=_settings(tmp_path),
        note_service=NoteService(sessions),
        active_profile_id=profile.id,
        preference_service=preferences,
        profile_service=ProfileService(sessions),
        tray_adapter=tray,
        startup_adapter=WindowsStartupAdapter(MemoryStartupStore()),
    )
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    try:
        if tray.capability().supported:
            window.close()
            assert window.isHidden()
            window.quit_application()
        else:
            window.close()
            assert not window.isVisible()
    finally:
        engine.dispose()


def test_close_without_tray_support_exits_normally(qtbot, tmp_path: Path) -> None:
    window = MainWindow(settings=_settings(tmp_path), tray_adapter=UnavailableTray())
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    window.close()
    assert not window.isVisible()


def test_main_window_opens_mini_mode_quick_note_and_floating_clock(qtbot, tmp_path: Path) -> None:
    window = MainWindow(settings=_settings(tmp_path), tray_adapter=UnavailableTray())
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)

    window.show_mini_mode()
    assert window._mini_mode is not None
    assert window._mini_mode.isVisible()
    assert window.isHidden()

    window.show_quick_note()
    window.show_floating_clock()
    assert window._quick_note is not None and window._quick_note.isVisible()
    assert window._floating_clock is not None and window._floating_clock.isVisible()

    window.show_main_window()
    assert window.isVisible()
    window.quit_application()
    assert not window.isVisible()
