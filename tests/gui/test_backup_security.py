"""Settings backup/security pages and unlock dialog GUI tests."""

from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QLabel

from kara.application.backup.service import BackupService
from kara.application.contacts.service import ContactService
from kara.application.preferences.service import PreferenceService
from kara.application.profiles.service import ProfileService
from kara.application.security.service import LockService
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.repositories.profiles import ProfileRepository
from kara.infrastructure.platform.startup import MemoryStartupStore, WindowsStartupAdapter
from kara.presentation.lock_dialog import LockDialog
from kara.presentation.main_window import MainWindow


def test_settings_backup_and_security_pages_are_wired(qtbot, tmp_path: Path) -> None:
    engine = create_database_engine(tmp_path / "gui.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
    window = MainWindow(
        settings=QSettings(str(tmp_path / "gui.ini"), QSettings.Format.IniFormat),
        contact_service=ContactService(sessions),
        active_profile_id=profile.id,
        preference_service=PreferenceService(sessions),
        profile_service=ProfileService(sessions),
        backup_service=BackupService(sessions, tmp_path / "gui.sqlite3", tmp_path / "backups"),
        lock_service=LockService(sessions),
        startup_adapter=WindowsStartupAdapter(MemoryStartupStore()),
    )
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    try:
        assert window.settings_page is not None
        qtbot.mouseClick(window.sidebar.button_for("settings"), Qt.MouseButton.LeftButton)
        page = window.settings_page
        page.section_list.setCurrentRow(12)
        page.backup_now_button.click()
        assert page.backup_history.rowCount() >= 1
        kind_item = page.backup_history.item(0, 1)
        time_item = page.backup_history.item(0, 0)
        size_item = page.backup_history.item(0, 3)
        assert kind_item is not None and kind_item.text() == "دستی"
        assert time_item is not None and not time_item.text().isdigit()
        assert size_item is not None and "بایت" in size_item.text()
        page.backup_history.setCurrentCell(0, 0)
        selected_path = page.selected_backup_path()
        assert selected_path
        assert Path(selected_path).is_file()
        assert (
            page.backup_history.selectionMode() == page.backup_history.SelectionMode.SingleSelection
        )
        page.section_list.setCurrentRow(13)
        assert "رمز" in page.encryption_note.text()
        brand = window.sidebar.findChild(QLabel, "AppBrand")
        assert brand is not None
        assert brand.text() == "دستیار رومیزی"
    finally:
        window.close()
        engine.dispose()


def test_scheduled_backup_failure_is_reported_without_paths(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    engine = create_database_engine(tmp_path / "backup-fail.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
    backup = BackupService(sessions, tmp_path / "backup-fail.sqlite3", tmp_path / "backups")
    window = MainWindow(
        settings=QSettings(str(tmp_path / "backup-fail.ini"), QSettings.Format.IniFormat),
        contact_service=ContactService(sessions),
        active_profile_id=profile.id,
        preference_service=PreferenceService(sessions),
        profile_service=ProfileService(sessions),
        backup_service=backup,
    )
    qtbot.addWidget(window)
    warnings: list[str] = []
    monkeypatch.setattr(
        "kara.presentation.main_window.show_warning",
        lambda _parent, _title, text: warnings.append(text),
    )

    def fail_scheduled() -> None:
        raise OSError("C:/secret/path")

    monkeypatch.setattr(backup, "maybe_run_scheduled", fail_scheduled)
    try:
        window.show()
        window._run_scheduled_backup()
        assert warnings
        assert "secret" not in warnings[0]
        assert window.settings_page is not None
        assert "انجام نشد" in window.settings_page.status_label.text()
    finally:
        window.close()
        engine.dispose()


def test_lock_dialog_accepts_the_correct_password(qtbot, tmp_path: Path) -> None:
    engine = create_database_engine(tmp_path / "lock.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    lock = LockService(sessions)
    lock.enable("secret-password")
    dialog = LockDialog(lock)
    qtbot.addWidget(dialog)
    dialog.password_input.setText("secret-password")
    dialog._try_unlock()
    assert dialog.result() == dialog.DialogCode.Accepted
    engine.dispose()


def test_lock_dialog_cancel_does_not_request_exit(qtbot, tmp_path: Path) -> None:
    engine = create_database_engine(tmp_path / "lock-cancel.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    lock = LockService(sessions)
    lock.enable("secret-password")
    dialog = LockDialog(lock)
    qtbot.addWidget(dialog)
    dialog.reject()
    assert dialog.exit_requested is False
    assert dialog.result() == dialog.DialogCode.Rejected
    engine.dispose()


def test_locked_session_hides_secondary_windows_and_privacy_notices(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    from datetime import UTC, datetime

    from kara.application.reminders.service import ReminderService
    from kara.domain.reminders import LocalDueInput, RecurrenceRule, ReminderDraft
    from kara.infrastructure.platform.notifications import RecordingNotificationAdapter

    engine = create_database_engine(tmp_path / "lock-cover.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
    lock = LockService(sessions)
    lock.enable("secret-password")
    reminders = ReminderService(sessions)
    adapter = RecordingNotificationAdapter(supported=True)
    window = MainWindow(
        settings=QSettings(str(tmp_path / "lock-cover.ini"), QSettings.Format.IniFormat),
        contact_service=ContactService(sessions),
        active_profile_id=profile.id,
        preference_service=PreferenceService(sessions),
        reminder_service=reminders,
        notification_adapter=adapter,
        lock_service=lock,
    )
    qtbot.addWidget(window)

    def stay_locked(*_args: object) -> bool:
        assert window._ui_locked is True
        assert window.isVisible() is False
        assert window._quick_note is not None
        assert window._quick_note.isVisible() is False
        window.show_quick_note()
        assert window._quick_note.isVisible() is False
        assert window._shortcuts
        assert all(not shortcut.isEnabled() for shortcut in window._shortcuts)
        scheduler = window.reminder_scheduler
        assert scheduler is not None
        local = datetime.now(UTC)
        reminders.save_reminder(
            profile.id,
            ReminderDraft(
                title="عنوان محرمانه",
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
            ),
        )
        scheduler.poll()
        assert adapter.messages
        assert adapter.messages[-1][0] == "یادآوری کارا"
        assert "عنوان محرمانه" not in adapter.messages[-1][1]
        return True

    monkeypatch.setattr("kara.presentation.main_window.prompt_unlock", stay_locked)
    try:
        window.show()
        window.show_quick_note()
        assert window._quick_note is not None
        assert window._quick_note.isVisible()
        window.lock_application()
        assert window._ui_locked is False
        assert window.isVisible()
        assert all(shortcut.isEnabled() for shortcut in window._shortcuts)
    finally:
        window.close()
        engine.dispose()


def test_selected_backup_row_can_restore_before_saving_settings(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    engine = create_database_engine(tmp_path / "restore-select.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
    window = MainWindow(
        settings=QSettings(str(tmp_path / "restore-select.ini"), QSettings.Format.IniFormat),
        contact_service=ContactService(sessions),
        active_profile_id=profile.id,
        preference_service=PreferenceService(sessions),
        profile_service=ProfileService(sessions),
        backup_service=BackupService(
            sessions, tmp_path / "restore-select.sqlite3", tmp_path / "backups"
        ),
        lock_service=LockService(sessions),
        startup_adapter=WindowsStartupAdapter(MemoryStartupStore()),
    )
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    restored: list[str] = []
    monkeypatch.setattr(
        "kara.presentation.settings.page.ask_confirm", lambda *_args, **_kwargs: True
    )
    monkeypatch.setattr(
        "kara.presentation.settings.page.QFileDialog.getOpenFileName",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("file dialog")),
    )
    try:
        assert window.settings_page is not None
        page = window.settings_page
        page.restore_requested.connect(restored.append)
        qtbot.mouseClick(window.sidebar.button_for("settings"), Qt.MouseButton.LeftButton)
        page.section_list.setCurrentRow(12)
        page.backup_now_button.click()
        page.backup_history.setCurrentCell(0, 0)
        selected = page.selected_backup_path()
        assert selected
        page.backup_restore_button.click()
        assert restored == [selected]
    finally:
        window.close()
        engine.dispose()
