"""Consistent SQLite snapshots using the SQLite backup API."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from kara.domain.backup import SQLITE_HEADER, BackupInspection, BackupValidationError

KNOWN_REVISIONS = frozenset(
    {
        "0001_application_metadata",
        "0002_profiles_contacts",
        "0003_notes_templates",
        "0004_reminders_activity",
        "0005_preferences_dashboard",
        "0006_backup_lock",
    }
)
REQUIRED_TABLES = frozenset(
    {
        "alembic_version",
        "application_metadata",
        "users",
        "contacts",
        "notes",
        "reminders",
        "app_lock",
        "backup_history",
    }
)


def backup_database(source: Path, destination: Path) -> BackupInspection:
    """Copy a live SQLite database into ``destination`` with the backup API."""
    source = Path(source)
    destination = Path(destination)
    if not source.is_file():
        raise BackupValidationError("پایگاه داده مبدأ برای پشتیبان پیدا نشد.")
    if source.resolve() == destination.resolve():
        raise BackupValidationError("مسیر پشتیبان نمی‌تواند همان پایگاه زنده باشد.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    try:
        _copy_with_backup_api(source, temporary)
        inspection = validate_backup(temporary)
        os.replace(temporary, destination)
        _restrict_permissions(destination)
        return BackupInspection(
            path=destination,
            schema_revision=inspection.schema_revision,
            page_count=inspection.page_count,
            size_bytes=destination.stat().st_size,
        )
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def validate_backup(path: Path) -> BackupInspection:
    """Reject a file that is not a readable, compatible KARA SQLite backup."""
    path = Path(path)
    if not path.is_file():
        raise BackupValidationError("فایل پشتیبان پیدا نشد.")
    try:
        with path.open("rb") as handle:
            header = handle.read(16)
    except OSError as exc:
        raise BackupValidationError("فایل پشتیبان قابل خواندن نیست.") from exc
    if header != SQLITE_HEADER:
        raise BackupValidationError("فایل انتخاب‌شده یک پایگاه SQLite معتبر نیست.")
    try:
        connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        raise BackupValidationError("فایل پشتیبان قابل خواندن نیست.") from exc
    try:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()
        if integrity is None or integrity[0] != "ok":
            raise BackupValidationError("یکپارچگی فایل پشتیبان تأیید نشد.")
        foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
        if foreign_keys:
            raise BackupValidationError("فایل پشتیبان ناسازگاری کلید خارجی دارد.")
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        missing = REQUIRED_TABLES - tables
        if missing:
            raise BackupValidationError("فایل پشتیبان جدول‌های لازم کارا را ندارد.")
        revision_row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        if revision_row is None or not isinstance(revision_row[0], str):
            raise BackupValidationError("نسخه طرح پایگاه در فایل پشتیبان موجود نیست.")
        revision = revision_row[0]
        if revision not in KNOWN_REVISIONS:
            raise BackupValidationError("نسخه فایل پشتیبان با این برنامه سازگار نیست.")
        page_count = int(connection.execute("PRAGMA page_count").fetchone()[0])
    except sqlite3.Error as exc:
        raise BackupValidationError("فایل پشتیبان آسیب دیده یا ناقص است.") from exc
    finally:
        connection.close()
    return BackupInspection(
        path=path,
        schema_revision=revision,
        page_count=page_count,
        size_bytes=path.stat().st_size,
    )


def restore_database(backup_path: Path, live_path: Path) -> BackupInspection:
    """Replace the live database with a validated backup after connections close."""
    inspection = validate_backup(backup_path)
    live_path = Path(live_path)
    live_path.parent.mkdir(parents=True, exist_ok=True)
    staging = live_path.with_name(live_path.name + ".restore-tmp")
    try:
        _copy_with_backup_api(backup_path, staging)
        validate_backup(staging)
        _remove_sidecar_files(live_path)
        os.replace(staging, live_path)
        _remove_sidecar_files(live_path)
        _restrict_permissions(live_path)
    except Exception:
        staging.unlink(missing_ok=True)
        raise
    return inspection


def _copy_with_backup_api(source: Path, destination: Path) -> None:
    destination.unlink(missing_ok=True)
    source_connection = sqlite3.connect(str(source))
    destination_connection = sqlite3.connect(str(destination))
    try:
        source_connection.backup(destination_connection)
        destination_connection.commit()
    except sqlite3.Error as exc:
        raise BackupValidationError("تهیه نسخه پشتیبان SQLite ناموفق بود.") from exc
    finally:
        destination_connection.close()
        source_connection.close()


def _remove_sidecar_files(database_path: Path) -> None:
    for suffix in ("-wal", "-shm"):
        Path(str(database_path) + suffix).unlink(missing_ok=True)


def _restrict_permissions(path: Path) -> None:
    if os.name != "nt":
        os.chmod(path, 0o600)
