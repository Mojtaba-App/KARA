"""SQLite backup API, restore, retention, and lock persistence tests."""

from pathlib import Path

import pytest
from sqlalchemy import text

from kara.application.backup.service import BackupService
from kara.application.security.service import LockService
from kara.domain.backup import BackupSettings, BackupValidationError
from kara.domain.security import LockValidationError
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.repositories.profiles import ProfileRepository
from kara.infrastructure.logging_setup import configure_logging


def _runtime(tmp_path: Path):
    database_path = tmp_path / "kara.sqlite3"
    engine = create_database_engine(database_path)
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        ProfileRepository.ensure_default_profile(session)
    backup = BackupService(sessions, database_path, tmp_path / "backups")
    lock = LockService(sessions)
    return engine, sessions, database_path, backup, lock


def test_backup_uses_sqlite_api_and_validates_snapshot(tmp_path: Path) -> None:
    engine, _sessions, database_path, backup, _lock = _runtime(tmp_path)
    try:
        report = backup.create_backup()
        assert report.path.is_file()
        assert report.path.resolve() != database_path.resolve()
        inspected = backup.inspect(report.path)
        assert inspected.schema_revision == "0006_backup_lock"
        assert backup.list_history()[0].status == "ok"
    finally:
        engine.dispose()


def test_backup_without_kara_tables_is_rejected(tmp_path: Path) -> None:
    import sqlite3

    engine, _sessions, _database_path, backup, _lock = _runtime(tmp_path)
    incomplete = tmp_path / "incomplete.sqlite3"
    connection = sqlite3.connect(incomplete)
    try:
        connection.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
        connection.execute("INSERT INTO alembic_version (version_num) VALUES ('0006_backup_lock')")
        connection.execute("CREATE TABLE application_metadata (key TEXT PRIMARY KEY)")
        connection.execute("CREATE TABLE users (id TEXT PRIMARY KEY)")
        connection.commit()
    finally:
        connection.close()
    try:
        with pytest.raises(BackupValidationError, match="جدول"):
            backup.inspect(incomplete)
    finally:
        engine.dispose()


def test_corrupt_backup_is_rejected_without_changing_live_database(tmp_path: Path) -> None:
    engine, sessions, database_path, backup, _lock = _runtime(tmp_path)
    corrupt = tmp_path / "broken.sqlite3"
    corrupt.write_bytes(b"not a database")
    try:
        with pytest.raises(BackupValidationError):
            backup.inspect(corrupt)
        with sessions() as session:
            count = session.execute(text("SELECT count(*) FROM users")).scalar_one()
        assert count == 1
        assert database_path.is_file()
    finally:
        engine.dispose()


def test_restore_replaces_live_data_and_keeps_recovery_copy(tmp_path: Path) -> None:
    engine, sessions, database_path, backup, _lock = _runtime(tmp_path)
    snapshot = backup.create_backup()
    with sessions.begin() as session:
        session.execute(text("UPDATE users SET name = 'Changed'"))
    engine.dispose()

    engine = create_database_engine(database_path)
    sessions = create_session_factory(engine)
    backup = BackupService(sessions, database_path, tmp_path / "backups")
    try:
        report = backup.restore(snapshot.path, dispose_connections=engine.dispose)
        assert report.recovery_path is not None
        assert report.recovery_path.is_file()
    finally:
        engine.dispose()

    engine = create_database_engine(database_path)
    upgrade_database(engine)
    try:
        with engine.connect() as connection:
            name = connection.execute(text("SELECT name FROM users")).scalar_one()
        assert name == "Default"
    finally:
        engine.dispose()


def test_interrupted_restore_keeps_recovery_backup(tmp_path: Path, monkeypatch) -> None:
    engine, _sessions, database_path, backup, _lock = _runtime(tmp_path)
    snapshot = backup.create_backup()

    def fail_restore(*_args: object, **_kwargs: object) -> None:
        raise BackupValidationError("interrupted")

    monkeypatch.setattr("kara.application.backup.service.restore_database", fail_restore)
    try:
        with pytest.raises(BackupValidationError, match="interrupted"):
            backup.restore(snapshot.path, dispose_connections=engine.dispose)
        recovery_files = list((tmp_path / "backups").glob("kara-recovery-*.sqlite3"))
        assert recovery_files
        engine = create_database_engine(database_path)
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM users")).scalar_one() == 1
    finally:
        engine.dispose()


def test_retention_removes_oldest_managed_backups(tmp_path: Path) -> None:
    engine, _sessions, _database_path, backup, _lock = _runtime(tmp_path)
    try:
        backup.save_settings(BackupSettings(retention_count=1))
        first = backup.create_backup()
        second = backup.create_backup()
        assert second.path.is_file()
        assert not first.path.exists()
    finally:
        engine.dispose()


def test_lock_enable_unlock_change_and_recovery(tmp_path: Path) -> None:
    engine, _sessions, _database_path, _backup, lock = _runtime(tmp_path)
    try:
        recovery = lock.enable("secret-password")
        assert lock.is_enabled()
        assert lock.unlock("secret-password")
        assert not lock.unlock("wrong-password")
        lock.change_password("secret-password", "another-secret")
        assert lock.unlock("another-secret")
        outcome = lock.unlock_outcome(recovery)
        assert outcome.unlocked
        assert outcome.rotated_recovery
        assert not lock.unlock(recovery)
        assert lock.unlock(outcome.rotated_recovery)
        with pytest.raises(LockValidationError):
            lock.disable(outcome.rotated_recovery)
        lock.disable("another-secret")
        assert not lock.is_enabled()
        with pytest.raises(LockValidationError):
            lock.enable("short")
    finally:
        engine.dispose()


def test_logs_redact_password_assignments(tmp_path: Path) -> None:
    logger = configure_logging(tmp_path)
    logger.info("unlock password=super-secret")
    for handler in logger.handlers:
        handler.flush()
    content = (tmp_path / "kara.log").read_text(encoding="utf-8")
    assert "super-secret" not in content
    assert "password=[redacted]" in content
    for handler in tuple(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
