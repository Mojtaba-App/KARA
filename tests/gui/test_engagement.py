"""GUI coverage for periodic care notifications."""

from pathlib import Path

from PySide6.QtCore import QSettings, Qt

from kara.application.notes.service import NoteService
from kara.application.preferences.service import PreferenceService
from kara.application.profiles.service import ProfileService
from kara.application.reminders.service import ReminderService
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.repositories.profiles import ProfileRepository
from kara.infrastructure.platform.notifications import RecordingNotificationAdapter
from kara.presentation.engagement import EngagementContext, EngagementNotifier
from kara.presentation.main_window import MainWindow


def test_engagement_notifier_delivers_then_pauses_when_locked(qtbot) -> None:
    adapter = RecordingNotificationAdapter()
    notifier = EngagementNotifier(
        adapter,
        lambda: EngagementContext(incomplete_reminders=1),
        interval_ms=60_000,
    )
    try:
        notifier.poll()
        assert adapter.messages == [("کارا", "یادداشت‌ها را ذخیره کردی؟")]
        notifier.set_paused(True)
        notifier.poll()
        assert len(adapter.messages) == 1
        notifier.set_paused(False)
        notifier.poll()
        assert len(adapter.messages) == 2
        assert adapter.messages[1][0] == "کارا"
        assert adapter.messages[1][1] != adapter.messages[0][1]
    finally:
        notifier.stop()


def test_disabled_or_unsupported_engagement_notices_are_not_delivered(qtbot) -> None:
    adapter = RecordingNotificationAdapter(supported=False)
    notifier = EngagementNotifier(
        adapter,
        lambda: EngagementContext(),
        interval_ms=60_000,
    )
    try:
        notifier.poll()
        assert adapter.messages == []
        supported = RecordingNotificationAdapter()
        notifier.set_adapter(supported)
        notifier.apply_settings(enabled=False, per_hour=3)
        notifier.poll()
        assert supported.messages == []
    finally:
        notifier.stop()


def test_main_window_starts_engagement_notices_for_the_active_profile(
    qtbot, tmp_path: Path
) -> None:
    engine = create_database_engine(tmp_path / "engagement.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
    settings = QSettings(str(tmp_path / "engagement.ini"), QSettings.Format.IniFormat)
    adapter = RecordingNotificationAdapter()
    window = MainWindow(
        settings=settings,
        active_profile_id=profile.id,
        note_service=NoteService(sessions),
        reminder_service=ReminderService(sessions),
        notification_adapter=adapter,
        preference_service=PreferenceService(sessions, recovery_dir=tmp_path / "recovery"),
        profile_service=ProfileService(sessions),
    )
    qtbot.addWidget(window)
    try:
        assert window.engagement_notifier is not None
        window.engagement_notifier.poll()
        assert adapter.messages
        title, body = adapter.messages[-1]
        assert title == "کارا"
        assert body in {
            "یادداشت‌ها را ذخیره کردی؟",
            "برای امنیت بهتر رمز عبور بگذارید.",
            "یادآوری‌ها را کامل کردی؟",
            "همه چیز را ذخیره کردی؟",
        }
    finally:
        window.close()
        engine.dispose()


def test_settings_save_engagement_cadence(qtbot, tmp_path: Path) -> None:
    engine = create_database_engine(tmp_path / "engagement-settings.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
    preferences = PreferenceService(sessions, recovery_dir=tmp_path / "recovery")
    profiles = ProfileService(sessions)
    settings = QSettings(str(tmp_path / "engagement-settings.ini"), QSettings.Format.IniFormat)
    window = MainWindow(
        settings=settings,
        active_profile_id=profile.id,
        note_service=NoteService(sessions),
        preference_service=preferences,
        profile_service=profiles,
        notification_adapter=RecordingNotificationAdapter(),
    )
    qtbot.addWidget(window)
    try:
        assert window.settings_page is not None
        qtbot.mouseClick(window.sidebar.button_for("settings"), Qt.MouseButton.LeftButton)
        page = window.settings_page
        page.section_list.setCurrentRow(7)
        assert page.section_title.text() == "اعلان‌ها"
        page.engagement_checkbox.setChecked(False)
        page.engagement_spin.setValue(2)
        page.save_button.click()
        snapshot = preferences.load(profile.id)
        assert snapshot.engagement_notifications_enabled is False
        assert snapshot.engagement_notifications_per_hour == 2
        assert window.engagement_notifier is not None
        adapter = RecordingNotificationAdapter()
        window.engagement_notifier.set_adapter(adapter)
        window.engagement_notifier.poll()
        assert adapter.messages == []
        page.search_input.setText("دوره‌ای")
        visible = [
            page.section_list.item(index).text()
            for index in range(page.section_list.count())
            if not page.section_list.item(index).isHidden()
        ]
        assert visible == ["اعلان‌ها"]
        assert page.layoutDirection() is Qt.LayoutDirection.RightToLeft
    finally:
        window.close()
        engine.dispose()
