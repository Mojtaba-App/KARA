"""Backup history persistence without personal record contents."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from kara.infrastructure.database.models.backup import BackupHistory


def _utc_now_seconds() -> int:
    return int(datetime.now(UTC).timestamp())


class BackupHistoryRepository:
    """Store and list installation-wide backup events."""

    def add(
        self,
        session: Session,
        *,
        kind: str,
        status: str,
        path: str,
        schema_revision: str,
        size_bytes: int,
    ) -> BackupHistory:
        """Insert one history row and return it."""
        row = BackupHistory(
            kind=kind,
            status=status,
            path=path,
            schema_revision=schema_revision,
            size_bytes=size_bytes,
            created_at_utc=_utc_now_seconds(),
        )
        session.add(row)
        session.flush()
        return row

    def list_recent(self, session: Session, *, limit: int = 50) -> list[BackupHistory]:
        """Return newest backup events first."""
        statement = (
            select(BackupHistory)
            .order_by(BackupHistory.created_at_utc.desc(), BackupHistory.id.desc())
            .limit(limit)
        )
        return list(session.scalars(statement))

    def list_successful_files(
        self, session: Session, *, kind: str | None = None
    ) -> list[BackupHistory]:
        """Return successful file-producing backup rows, oldest first."""
        statement = select(BackupHistory).where(BackupHistory.status == "ok")
        if kind is not None:
            statement = statement.where(BackupHistory.kind == kind)
        statement = statement.order_by(BackupHistory.created_at_utc.asc(), BackupHistory.id.asc())
        return list(session.scalars(statement))
