"""Application entry point and startup health-check command."""

import argparse
import sys
from collections.abc import Sequence

from PySide6.QtCore import QCoreApplication, QSettings, Qt
from PySide6.QtWidgets import QApplication

from kara import __version__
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
from kara.core.errors import KaraError
from kara.core.runtime import Runtime, initialize_runtime
from kara.infrastructure.assistant.http import UrllibTransport
from kara.infrastructure.assistant.secrets import DpapiSecretStore
from kara.presentation.branding import apply_application_icon
from kara.presentation.design_system import ThemeManager, ThemeMode
from kara.presentation.fonts import FontManager
from kara.presentation.lock_dialog import prompt_unlock
from kara.presentation.main_window import MainWindow
from kara.presentation.messages import show_error
from kara.presentation.rtl import install_rtl_input_filter

RESTART_EXIT_CODE = 75


def _create_application(arguments: Sequence[str]) -> QApplication:
    app = QApplication(list(arguments))
    QCoreApplication.setOrganizationName("KARA")
    QCoreApplication.setApplicationName("KARA")
    QCoreApplication.setApplicationVersion(__version__)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    apply_application_icon(app)
    install_rtl_input_filter(app)
    font_selection = FontManager().load()
    FontManager.apply(app, font_selection)
    theme_manager = ThemeManager(app, font_selection.family)
    theme_manager.apply(ThemeMode.SYSTEM)
    app._kara_theme_manager = theme_manager  # type: ignore[attr-defined]
    return app


def _unlock_if_needed(lock_service: LockService) -> bool:
    if not lock_service.is_enabled():
        return True
    return prompt_unlock(lock_service)


def _run_session(app: QApplication, *, check_only: bool) -> int:
    runtime: Runtime | None = None
    try:
        runtime = initialize_runtime()
    except (KaraError, OSError) as exc:
        print(f"KARA startup failed ({type(exc).__name__}).", file=sys.stderr)
        if not check_only:
            show_error(
                None,
                "خطای راه‌اندازی کارا",
                "کارا نتوانست داده‌های محلی برنامه را آماده کند. "
                "گزارش برنامه و مجوزهای ذخیره‌سازی را بررسی کنید.",
            )
        return 1

    if check_only:
        runtime.close()
        return 0

    lock_service = LockService(runtime.session_factory)
    if not _unlock_if_needed(lock_service):
        runtime.close()
        return 0

    settings = QSettings()
    profile_service = ProfileService(runtime.session_factory)
    preference_service = PreferenceService(
        runtime.session_factory,
        recovery_dir=runtime.paths.config_dir / "recovery",
    )
    backup_service = BackupService(
        runtime.session_factory,
        runtime.database_path,
        runtime.paths.data_dir / "backups",
    )
    assistant_service = AssistantService(
        preference_service,
        DpapiSecretStore(runtime.paths.config_dir / "assistant-secrets"),
        UrllibTransport(),
        allow_local_http=True,
    )
    preferred = settings.value("profiles/active_id")
    preferred_id = preferred if isinstance(preferred, str) else runtime.active_profile_id
    profile = profile_service.resolve_startup_profile(preferred_id)
    preference_service.migrate_qsettings(profile.id, settings)
    settings.setValue("profiles/active_id", profile.id)
    settings.sync()
    window = MainWindow(
        settings=settings,
        contact_service=ContactService(runtime.session_factory),
        active_profile_id=profile.id,
        contact_import_service=ContactImportService(runtime.session_factory),
        contact_export_service=ContactExportService(runtime.session_factory),
        note_service=NoteService(runtime.session_factory),
        reminder_service=ReminderService(runtime.session_factory),
        preference_service=preference_service,
        profile_service=profile_service,
        backup_service=backup_service,
        lock_service=lock_service,
        assistant_service=assistant_service,
        dispose_database=runtime.close,
        reopen_database=runtime.reopen,
    )
    try:
        window.show()
        app.exec()
        if window.restart_requested:
            return RESTART_EXIT_CODE
        return 0
    finally:
        window.quit_application()
        runtime.close()


def main(argv: Sequence[str] | None = None) -> int:
    """Start KARA or validate its local foundation with ``--check``."""
    arguments = list(argv) if argv is not None else sys.argv
    parser = argparse.ArgumentParser(prog="kara")
    parser.add_argument(
        "--check",
        action="store_true",
        help="initialize configuration and database, then exit without showing a window",
    )
    parsed, qt_arguments = parser.parse_known_args(arguments[1:])
    app_arguments = [arguments[0], *qt_arguments]
    app = _create_application(app_arguments)

    if parsed.check:
        return _run_session(app, check_only=True)

    while True:
        code = _run_session(app, check_only=False)
        if code != RESTART_EXIT_CODE:
            return code


if __name__ == "__main__":
    raise SystemExit(main())
