"""Application-lock persistence for hashes and throttling state."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from kara.infrastructure.database.models.security import AppLock


def _utc_now_seconds() -> int:
    return int(datetime.now(UTC).timestamp())


class AppLockRepository:
    """Read and update the singleton lock record."""

    def get_or_create(self, session: Session) -> AppLock:
        """Return the singleton lock row, creating a disabled record if needed."""
        row = session.get(AppLock, 1)
        if row is not None:
            return row
        row = AppLock(
            id=1,
            enabled=False,
            password_hash="",
            recovery_hash="",
            failed_attempts=0,
            locked_until_utc=0,
            updated_at_utc=_utc_now_seconds(),
            algorithm="argon2id",
        )
        session.add(row)
        session.flush()
        return row
