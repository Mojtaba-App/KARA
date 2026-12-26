"""Backup validation errors, reports, and retention bounds."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

MIN_RETENTION_COUNT = 1
MAX_RETENTION_COUNT = 90
MIN_INTERVAL_HOURS = 1
MAX_INTERVAL_HOURS = 168
BACKUP_KINDS = frozenset({"manual", "scheduled", "recovery"})
SQLITE_HEADER = b"SQLite format 3\x00"


class BackupValidationError(ValueError):
    """Raised when a backup file, setting, or restore request is unsafe."""


@dataclass(frozen=True, slots=True)
class BackupSettings:
    """Application-wide backup location, retention, and schedule."""

    directory: str = ""
    retention_count: int = 7
    schedule_enabled: bool = False
    interval_hours: int = 24
    last_scheduled_utc: int = 0


@dataclass(frozen=True, slots=True)
class BackupInspection:
    """Non-sensitive result of inspecting one SQLite backup file."""

    path: Path
    schema_revision: str
    page_count: int
    size_bytes: int


@dataclass(frozen=True, slots=True)
class BackupReport:
    """Outcome of one backup or restore without personal record contents."""

    path: Path
    kind: str
    status: str
    schema_revision: str
    size_bytes: int
    history_id: int | None = None
    recovery_path: Path | None = None
    message: str = ""


def validate_retention_count(value: int) -> int:
    """Return a bounded backup retention count."""
    if type(value) is not int or not MIN_RETENTION_COUNT <= value <= MAX_RETENTION_COUNT:
        raise BackupValidationError("تعداد نگهداری پشتیبان باید بین ۱ و ۹۰ باشد.")
    return value


def validate_interval_hours(value: int) -> int:
    """Return a bounded scheduled-backup interval in hours."""
    if type(value) is not int or not MIN_INTERVAL_HOURS <= value <= MAX_INTERVAL_HOURS:
        raise BackupValidationError("فاصله پشتیبان زمان‌بندی‌شده باید بین ۱ و ۱۶۸ ساعت باشد.")
    return value
