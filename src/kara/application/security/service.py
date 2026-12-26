"""Optional application lock with Argon2id hashes and unlock throttling."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session, sessionmaker

from kara.domain.security import (
    ENCRYPTION_DECISION,
    ENCRYPTION_DECISION_REASON,
    LockoutError,
    LockValidationError,
    lockout_seconds,
    validate_idle_lock_minutes,
    validate_password,
)
from kara.infrastructure.database.repositories.lock import AppLockRepository
from kara.infrastructure.database.repositories.metadata import MetadataRepository
from kara.infrastructure.security.passwords import Argon2PasswordHasher

_IDLE_KEY = "security.idle_lock_minutes"


@dataclass(frozen=True, slots=True)
class UnlockOutcome:
    """Result of one unlock attempt, including a rotated recovery code when used."""

    unlocked: bool
    rotated_recovery: str | None = None


def _utc_now_seconds() -> int:
    return int(datetime.now(UTC).timestamp())


class LockService:
    """Enable, verify, and disable the local UI lock."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        *,
        hasher: Argon2PasswordHasher | None = None,
        repository: AppLockRepository | None = None,
        metadata: MetadataRepository | None = None,
    ) -> None:
        self._sessions = sessions
        self._hasher = hasher or Argon2PasswordHasher()
        self._repository = repository or AppLockRepository()
        self._metadata = metadata or MetadataRepository()

    def encryption_status(self) -> tuple[str, str]:
        """Return the Phase 10 encryption decision and its user-facing reason."""
        return ENCRYPTION_DECISION, ENCRYPTION_DECISION_REASON

    def is_enabled(self) -> bool:
        """Return whether the application currently requires an unlock."""
        with self._sessions.begin() as session:
            return bool(self._repository.get_or_create(session).enabled)

    def idle_lock_minutes(self) -> int:
        """Return the idle interval that should lock the UI."""
        with self._sessions() as session:
            raw = self._metadata.get(session, _IDLE_KEY)
        try:
            return validate_idle_lock_minutes(int(raw)) if raw is not None else 0
        except (LockValidationError, TypeError, ValueError):
            return 0

    def set_idle_lock_minutes(self, minutes: int) -> int:
        """Persist the idle-lock interval."""
        value = validate_idle_lock_minutes(minutes)
        with self._sessions.begin() as session:
            self._metadata.set(session, _IDLE_KEY, value)
        return value

    def enable(self, password: str) -> str:
        """Turn the lock on and return a one-time recovery code."""
        secret = validate_password(password)
        recovery = self._new_recovery_code()
        with self._sessions.begin() as session:
            row = self._repository.get_or_create(session)
            if row.enabled:
                raise LockValidationError("قفل برنامه از قبل فعال است.")
            row.enabled = True
            row.password_hash = self._hasher.hash(secret)
            row.recovery_hash = self._hasher.hash(recovery)
            row.failed_attempts = 0
            row.locked_until_utc = 0
            row.algorithm = "argon2id"
            row.updated_at_utc = _utc_now_seconds()
        return recovery

    def disable(self, password: str) -> None:
        """Turn the lock off after verifying the current password."""
        self._require_password(password, allow_recovery=False)
        with self._sessions.begin() as session:
            row = self._repository.get_or_create(session)
            row.enabled = False
            row.password_hash = ""
            row.recovery_hash = ""
            row.failed_attempts = 0
            row.locked_until_utc = 0
            row.updated_at_utc = _utc_now_seconds()

    def change_password(self, current_password: str, new_password: str) -> None:
        """Replace the lock password after verifying the current one."""
        self._require_password(current_password, allow_recovery=False)
        secret = validate_password(new_password)
        with self._sessions.begin() as session:
            row = self._repository.get_or_create(session)
            row.password_hash = self._hasher.hash(secret)
            row.failed_attempts = 0
            row.locked_until_utc = 0
            row.updated_at_utc = _utc_now_seconds()

    def unlock(self, password: str) -> bool:
        """Return whether the password or recovery code unlocks the application."""
        return self.unlock_outcome(password).unlocked

    def unlock_outcome(self, password: str) -> UnlockOutcome:
        """Unlock with the password or a one-time recovery code."""
        return self._attempt(password, allow_recovery=True)

    def _require_password(self, password: str, *, allow_recovery: bool) -> None:
        if not self._attempt(password, allow_recovery=allow_recovery).unlocked:
            raise LockValidationError("گذرواژه نادرست است.")

    def _attempt(self, password: str, *, allow_recovery: bool) -> UnlockOutcome:
        now = _utc_now_seconds()
        with self._sessions.begin() as session:
            row = self._repository.get_or_create(session)
            if not row.enabled:
                return UnlockOutcome(True)
            if row.locked_until_utc > now:
                raise LockoutError("به دلیل تلاش‌های ناموفق، کمی بعد دوباره تلاش کنید.")
            password_ok = bool(row.password_hash) and self._hasher.verify(
                row.password_hash, password
            )
            recovery_ok = (
                allow_recovery
                and bool(row.recovery_hash)
                and self._hasher.verify(row.recovery_hash, password)
            )
            if password_ok or recovery_ok:
                rotated = None
                if recovery_ok and not password_ok:
                    rotated = self._new_recovery_code()
                    row.recovery_hash = self._hasher.hash(rotated)
                row.failed_attempts = 0
                row.locked_until_utc = 0
                row.updated_at_utc = now
                return UnlockOutcome(True, rotated)
            row.failed_attempts += 1
            delay = lockout_seconds(row.failed_attempts)
            row.locked_until_utc = now + delay if delay else 0
            row.updated_at_utc = now
            return UnlockOutcome(False)

    def _new_recovery_code(self) -> str:
        raw = secrets.token_hex(8).upper()
        return "-".join(raw[index : index + 4] for index in range(0, 16, 4))
