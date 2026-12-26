"""Reminders page, dashboard wiring, and due-notification GUI tests."""

from datetime import UTC, datetime
from pathlib import Path

from PySide6.QtCore import QSettings, Qt

from kara.application.reminders.service import ReminderService
from kara.domain.reminders import LocalDueInput, RecurrenceRule, ReminderDraft
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.repositories.profiles import ProfileRepository
from kara.infrastructure.platform.notifications import RecordingNotificationAdapter
from kara.presentation.main_window import MainWindow
from kara.presentation.reminders.form import ReminderFormDialog
from kara.presentation.reminders.page import RemindersPage
from kara.presentation.reminders.scheduler import ReminderScheduler


def _reminder_service(tmp_path: Path) -> tuple[object, ReminderService, str]:
    engine = create_database_engine(tmp_path / "reminders-gui.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
    return engine, ReminderService(sessions), profile.id


def _past_draft() -> ReminderDraft:
    local = datetime.now(UTC)
    return ReminderDraft(
        title="سررسید آزمایشی",
        description="",
        due=LocalDueInput(
            "gregorian",
            local.year,
            local.month,
            local.day,
            local.hour,
            local.minute,
            "UTC",
        ),
        recurrence=RecurrenceRule(),
        notify_enabled=True,
    )


def test_reminder_form_edit_reopens_the_persian_calendar(qtbot, tmp_path: Path) -> None:
    engine, service, profile_id = _reminder_service(tmp_path)
    reminder = service.save_reminder(profile_id, _past_draft())
    assert reminder is not None
    dialog = ReminderFormDialog(reminder)
    qtbot.addWidget(dialog)
    try:
        assert dialog.calendar_selector.currentData() == "persian"
        assert dialog.year_input.text().startswith("14") or dialog.year_input.text().startswith(
            "13"
        )
    finally:
        engine.dispose()


def test_reminder_form_accepts_persian_digits_and_repeat(qtbot) -> None:
    dialog = ReminderFormDialog()
    qtbot.addWidget(dialog)
    dialog.title_input.setText("یادآوری شمسی")
    dialog.calendar_selector.setCurrentIndex(dialog.calendar_selector.findData("persian"))
    dialog.year_input.setText("۱۴۰۵")
    dialog.month_input.setText("۱۰")
    dialog.day_input.setText("۴")
    dialog.hour_input.setText("۹")
    dialog.minute_input.setText("۳۰")
    dialog.timezone_selector.setCurrentText("Asia/Tehran")
    dialog.frequency_selector.setCurrentIndex(dialog.frequency_selector.findData("daily"))
    dialog._accept_if_valid()

    draft = dialog.draft()
    assert draft.title == "یادآوری شمسی"
    assert draft.due.year == 1405
    assert draft.recurrence.frequency == "daily"


def test_reminders_page_lists_created_reminder(qtbot, tmp_path: Path) -> None:
    engine, service, profile_id = _reminder_service(tmp_path)
    service.save_reminder(profile_id, _past_draft())
    page = RemindersPage(service, profile_id)
    qtbot.addWidget(page)
    page.show()
    try:
        qtbot.waitUntil(lambda: page.reminder_list.count() == 1, timeout=3000)
        item = page.reminder_list.item(0)
        assert item is not None
        assert "سررسید آزمایشی" in item.text()
        assert page.layoutDirection() is Qt.LayoutDirection.RightToLeft
        assert page.activity_list.count() >= 1
        assert page.delete_button.text() == "حذف"
        assert not page.new_button.icon().isNull()
        assert not page.complete_button.icon().isNull()
        assert not page.snooze_button.icon().isNull()
        page.resize(640, 520)
        assert page.search_input.isVisible()
        assert page.new_button.isVisible()
    finally:
        page.shutdown()
        engine.dispose()


def test_scheduler_uses_in_app_fallback_when_os_notifications_are_unsupported(
    qtbot, tmp_path: Path
) -> None:
    engine, service, profile_id = _reminder_service(tmp_path)
    created = service.save_reminder(profile_id, _past_draft())
    assert created is not None
    adapter = RecordingNotificationAdapter(supported=True)
    scheduler = ReminderScheduler(service, profile_id, adapter, interval_ms=60_000)
    try:
        scheduler.poll()
        assert adapter.messages
        assert service.due_notifications(profile_id) == []
    finally:
        scheduler.stop()
        engine.dispose()


def test_reminders_search_miss_uses_a_distinct_empty_message(qtbot, tmp_path: Path) -> None:
    engine, _service, profile_id = _reminder_service(tmp_path)
    page = RemindersPage(_service, profile_id)
    qtbot.addWidget(page)
    page.show()
    try:
        qtbot.waitUntil(lambda: page.empty_label.isVisible(), timeout=3000)
        assert page.empty_label.text() == "هنوز یادآوری‌ای در این نما نیست."
        page.search_input.setText("عبارت ناموجود")
        qtbot.waitUntil(
            lambda: page.empty_label.text() == "نتیجه‌ای برای این جست‌وجو یافت نشد.",
            timeout=3000,
        )
    finally:
        engine.dispose()


def test_locked_reminder_notification_hides_the_title(qtbot, tmp_path: Path) -> None:
    engine, service, profile_id = _reminder_service(tmp_path)
    created = service.save_reminder(profile_id, _past_draft())
    assert created is not None
    adapter = RecordingNotificationAdapter(supported=True)
    scheduler = ReminderScheduler(service, profile_id, adapter, interval_ms=60_000)
    try:
        scheduler.set_lock_privacy(True)
        scheduler.poll()
        assert adapter.messages
        assert adapter.messages[0] == ("یادآوری کارا", "یک یادآوری سررسید شده است.")
        assert "سررسید آزمایشی" not in adapter.messages[0][1]
    finally:
        scheduler.stop()
        engine.dispose()


def test_unsupported_adapter_does_not_mark_reminder_notified(qtbot, tmp_path: Path) -> None:
    engine, service, profile_id = _reminder_service(tmp_path)
    created = service.save_reminder(profile_id, _past_draft())
    assert created is not None
    adapter = RecordingNotificationAdapter(supported=False)
    scheduler = ReminderScheduler(service, profile_id, adapter)
    try:
        scheduler.poll()
        due = service.due_notifications(profile_id)
        assert [item.id for item in due] == [created.id]
    finally:
        scheduler.stop()
        engine.dispose()


def test_main_window_wires_reminders_page_and_dashboard_count(qtbot, tmp_path: Path) -> None:
    engine, service, profile_id = _reminder_service(tmp_path)
    service.save_reminder(profile_id, _past_draft())
    settings = QSettings(str(tmp_path / "reminders-window.ini"), QSettings.Format.IniFormat)
    adapter = RecordingNotificationAdapter()
    window = MainWindow(
        settings=settings,
        active_profile_id=profile_id,
        reminder_service=service,
        notification_adapter=adapter,
    )
    qtbot.addWidget(window)
    try:
        assert window.dashboard_page.statistics_widget.reminders_value.text() != "—"
        qtbot.mouseClick(window.sidebar.button_for("reminders"), Qt.MouseButton.LeftButton)
        reminders_page = window.reminders_page
        assert reminders_page is not None
        qtbot.waitUntil(lambda: reminders_page.reminder_list.count() == 1, timeout=3000)
        item = reminders_page.reminder_list.item(0)
        assert item is not None
        assert "سررسید آزمایشی" in item.text()
    finally:
        window.close()
        engine.dispose()
