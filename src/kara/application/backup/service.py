"""Manual, scheduled, and recovery backups plus validated restore."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from kara.domain.backup import (
    BACKUP_KINDS,
    BackupReport,
    BackupSettings,
    BackupValidationError,
    validate_interval_hours,
    validate_retention_count,
)
from kara.infrastructure.backup.sqlite_backup import (
    backup_database,
    restore_database,
    validate_backup,
)
from kara.infrastructure.database.models.backup import BackupHistory
from kara.infrastructure.database.repositories.backup import BackupHistoryRepository
from kara.infrastructure.database.repositories.metadata import MetadataRepository

_SETTINGS_KEY = "backup.settings"


def _utc_now_seconds() -> int:
    return int(datetime.now(UTC).timestamp())


class BackupService:
    """Create consistent SQLite backups and restore only after validation."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        database_path: Path,
        default_directory: Path,
        *,
        history: BackupHistoryRepository | None = None,
        metadata: MetadataRepository | None = None,
    ) -> None:
        self._sessions = sessions
        self._database_path = Path(database_path)
        self._default_directory = Path(default_directory)
        self._history = history or BackupHistoryRepository()
        self._metadata = metadata or MetadataRepository()

    @property
    def database_path(self) -> Path:
        """Return the live database path."""
        return self._database_path

    def load_settings(self) -> BackupSettings:
        """Return stored backup settings or safe defaults."""
        with self._sessions() as session:
            raw = self._metadata.get(session, _SETTINGS_KEY)
        if not isinstance(raw, dict):
            return BackupSettings()
        directory = raw.get("directory", "")
        retention = raw.get("retention_count", 7)
        schedule = raw.get("schedule_enabled", False)
        interval = raw.get("interval_hours", 24)
        last = raw.get("last_scheduled_utc", 0)
        try:
            return BackupSettings(
                directory=directory if isinstance(directory, str) else "",
                retention_count=validate_retention_count(int(retention)),
                schedule_enabled=bool(schedule) if type(schedule) is bool else False,
                interval_hours=validate_interval_hours(int(interval)),
                last_scheduled_utc=int(last) if type(last) is int else 0,
            )
        except (BackupValidationError, TypeError, ValueError):
            return BackupSettings()

    def save_settings(self, settings: BackupSettings) -> BackupSettings:
        """Validate and persist application-wide backup settings."""
        directory = settings.directory.strip()
        if directory:
            Path(directory).mkdir(parents=True, exist_ok=True)
        validated = BackupSettings(
            directory=directory,
            retention_count=validate_retention_count(settings.retention_count),
            schedule_enabled=bool(settings.schedule_enabled),
            interval_hours=validate_interval_hours(settings.interval_hours),
            last_scheduled_utc=settings.last_scheduled_utc,
        )
        with self._sessions.begin() as session:
            self._metadata.set(
                session,
                _SETTINGS_KEY,
                {
                    "directory": validated.directory,
                    "retention_count": validated.retention_count,
                    "schedule_enabled": validated.schedule_enabled,
                    "interval_hours": validated.interval_hours,
                    "last_scheduled_utc": validated.last_scheduled_utc,
                },
            )
        return validated

    def backup_directory(self) -> Path:
        """Return the configured backup directory, creating it when needed."""
        settings = self.load_settings()
        directory = Path(settings.directory) if settings.directory else self._default_directory
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    def create_backup(
        self, *, kind: str = "manual", destination: Path | None = None
    ) -> BackupReport:
        """Write one consistent snapshot and record a non-sensitive history row."""
        if kind not in BACKUP_KINDS:
            raise BackupValidationError("نوع پشتیبان پشتیبانی نمی‌شود.")
        target = Path(destination) if destination is not None else self._next_backup_path(kind)
        if target.resolve() == self._database_path.resolve():
            raise BackupValidationError("مسیر پشتیبان نمی‌تواند همان پایگاه زنده باشد.")
        inspection = backup_database(self._database_path, target)
        with self._sessions.begin() as session:
            row = self._history.add(
                session,
                kind=kind,
                status="ok",
                path=str(inspection.path),
                schema_revision=inspection.schema_revision,
                size_bytes=inspection.size_bytes,
            )
            history_id = row.id
        if kind != "recovery":
            self._apply_retention()
        if kind == "scheduled":
            settings = self.load_settings()
            self.save_settings(
                BackupSettings(
                    directory=settings.directory,
                    retention_count=settings.retention_count,
                    schedule_enabled=settings.schedule_enabled,
                    interval_hours=settings.interval_hours,
                    last_scheduled_utc=_utc_now_seconds(),
                )
            )
        return BackupReport(
            path=inspection.path,
            kind=kind,
            status="ok",
            schema_revision=inspection.schema_revision,
            size_bytes=inspection.size_bytes,
            history_id=history_id,
            message="پشتیبان با موفقیت تهیه شد.",
        )

    def maybe_run_scheduled(self) -> BackupReport | None:
        """Create a scheduled backup when the configured interval has elapsed."""
        settings = self.load_settings()
        if not settings.schedule_enabled:
            return None
        elapsed = _utc_now_seconds() - settings.last_scheduled_utc
        if settings.last_scheduled_utc and elapsed < settings.interval_hours * 3600:
            return None
        return self.create_backup(kind="scheduled")

    def inspect(self, path: Path) -> BackupReport:
        """Validate a candidate restore file without changing the live database."""
        inspection = validate_backup(path)
        return BackupReport(
            path=inspection.path,
            kind="manual",
            status="ok",
            schema_revision=inspection.schema_revision,
            size_bytes=inspection.size_bytes,
            message="فایل پشتیبان معتبر است.",
        )

    def restore(
        self,
        backup_path: Path,
        *,
        dispose_connections: Callable[[], None],
    ) -> BackupReport:
        """Create a recovery snapshot, then replace the live database."""
        inspection = validate_backup(backup_path)
        recovery = self.create_backup(kind="recovery")
        dispose_connections()
        restore_database(backup_path, self._database_path)
        return BackupReport(
            path=inspection.path,
            kind="manual",
            status="ok",
            schema_revision=inspection.schema_revision,
            size_bytes=inspection.size_bytes,
            recovery_path=recovery.path,
            message="بازیابی انجام شد. برای ادامه، کارا دوباره راه‌اندازی می‌شود.",
        )

    def list_history(self, *, limit: int = 50) -> list[BackupHistory]:
        """Return recent backup and restore events."""
        with self._sessions() as session:
            return self._history.list_recent(session, limit=limit)

    def _next_backup_path(self, kind: str) -> Path:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        prefix = "kara-recovery" if kind == "recovery" else "kara-backup"
        return self.backup_directory() / f"{prefix}-{stamp}.sqlite3"

    def _apply_retention(self) -> None:
        settings = self.load_settings()
        directory = self.backup_directory().resolve()
        with self._sessions() as session:
            rows = [
                row
                for row in self._history.list_successful_files(session)
                if row.kind in {"manual", "scheduled"}
            ]
        extra = rows[: max(0, len(rows) - settings.retention_count)]
        for row in extra:
            path = Path(row.path)
            try:
                resolved = path.resolve()
            except OSError:
                continue
            if resolved.parent == directory and resolved.is_file():
                resolved.unlink(missing_ok=True)
