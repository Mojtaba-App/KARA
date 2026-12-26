"""Profile-scoped activity log persistence with retention cleanup."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from kara.domain.activity import ActivityEventDraft, validate_retention_days
from kara.infrastructure.database.models.activity import ActivityLog
from kara.infrastructure.database.models.profile import Profile


def _utc_now_seconds() -> int:
    return int(datetime.now(UTC).timestamp())


class ActivityRepository:
    """Database operations for non-sensitive activity events."""

    @staticmethod
    def _require_active_profile(session: Session, profile_id: str) -> None:
        if (
            not profile_id
            or session.scalar(
                select(Profile.id).where(Profile.id == profile_id, Profile.is_active.is_(True))
            )
            is None
        ):
            raise LookupError("The requested active profile does not exist.")

    def record(
        self,
        session: Session,
        profile_id: str,
        draft: ActivityEventDraft,
        *,
        created_at_utc: int | None = None,
    ) -> ActivityLog:
        """Insert one activity event inside the caller's transaction."""
        self._require_active_profile(session, profile_id)
        event = ActivityLog(
            profile_id=profile_id,
            event_type=draft.event_type,
            entity_type=draft.entity_type,
            entity_id=draft.entity_id,
            metadata_json=draft.metadata_json(),
            created_at_utc=created_at_utc if created_at_utc is not None else _utc_now_seconds(),
        )
        session.add(event)
        session.flush()
        return event

    def list_recent(
        self,
        session: Session,
        profile_id: str,
        *,
        limit: int = 20,
    ) -> list[ActivityLog]:
        """Return the newest profile-owned activity events."""
        self._require_active_profile(session, profile_id)
        bounded = max(1, min(limit, 100))
        statement = (
            select(ActivityLog)
            .where(ActivityLog.profile_id == profile_id)
            .order_by(ActivityLog.created_at_utc.desc(), ActivityLog.id.desc())
            .limit(bounded)
        )
        return list(session.scalars(statement))

    def purge_expired(
        self,
        session: Session,
        *,
        retention_days: int,
        now_utc: int | None = None,
    ) -> int:
        """Delete activity rows older than the configured retention window."""
        days = validate_retention_days(retention_days)
        cutoff = (now_utc if now_utc is not None else _utc_now_seconds()) - (days * 86_400)
        result = session.execute(delete(ActivityLog).where(ActivityLog.created_at_utc < cutoff))
        return int(result.rowcount or 0)
