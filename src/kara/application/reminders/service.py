"""Reminder and activity use cases with explicit profile scope."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime

from sqlalchemy.orm import Session, sessionmaker

from kara.domain.activity import (
    DEFAULT_ACTIVITY_RETENTION_DAYS,
    ActivityEventDraft,
    validate_retention_days,
)
from kara.domain.reminders import (
    SNOOZE_MINUTES,
    ReminderDraft,
    ReminderValidationError,
    local_date_bounds_utc,
    next_occurrence,
    resolve_timezone,
    system_timezone_id,
)
from kara.infrastructure.database.models.activity import ActivityLog
from kara.infrastructure.database.models.reminder import Reminder
from kara.infrastructure.database.repositories.activity import ActivityRepository
from kara.infrastructure.database.repositories.reminders import ReminderRepository


def _utc_now_seconds() -> int:
    return int(datetime.now(UTC).timestamp())


class ReminderService:
    """Commit reminder workflows atomically and record non-sensitive activity."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        repository: ReminderRepository | None = None,
        activity: ActivityRepository | None = None,
        *,
        retention_days: int = DEFAULT_ACTIVITY_RETENTION_DAYS,
        now_provider: Callable[[], int] | None = None,
    ) -> None:
        self._sessions = sessions
        self._repository = repository or ReminderRepository()
        self._activity = activity or ActivityRepository()
        self._retention_days = validate_retention_days(retention_days)
        self._now_provider = now_provider or _utc_now_seconds

    @property
    def retention_days(self) -> int:
        """Return the configured activity retention window."""
        return self._retention_days

    def set_retention_days(self, retention_days: int) -> None:
        """Replace the in-memory retention window after validation."""
        self._retention_days = validate_retention_days(retention_days)

    def save_reminder(
        self,
        profile_id: str,
        draft: ReminderDraft,
        *,
        reminder_id: int | None = None,
    ) -> Reminder | None:
        """Create or update one reminder and record a matching activity event."""
        now = self._now_provider()
        with self._sessions.begin() as session:
            reminder: Reminder | None
            if reminder_id is None:
                reminder = self._repository.create(session, profile_id, draft, now_utc=now)
                event_type = "reminder.created"
            else:
                reminder = self._repository.update(
                    session, profile_id, reminder_id, draft, now_utc=now
                )
                if reminder is None:
                    return None
                event_type = "reminder.updated"
            self._record(
                session,
                profile_id,
                event_type,
                reminder.id,
                {
                    "frequency": draft.recurrence.frequency,
                    "notify_enabled": draft.notify_enabled,
                },
                now,
            )
            self._activity.purge_expired(session, retention_days=self._retention_days, now_utc=now)
            return reminder

    def get(
        self,
        profile_id: str,
        reminder_id: int,
        *,
        include_deleted: bool = False,
    ) -> Reminder | None:
        """Read one reminder inside an explicit profile boundary."""
        with self._sessions() as session:
            return self._repository.get(
                session, profile_id, reminder_id, include_deleted=include_deleted
            )

    def list_reminders(
        self,
        profile_id: str,
        *,
        query: str = "",
        view: str = "active",
        sort_by: str = "due",
        descending: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Reminder]:
        """Return one bounded page of profile-owned reminders."""
        with self._sessions() as session:
            return self._repository.list_reminders(
                session,
                profile_id,
                query=query,
                view=view,
                sort_by=sort_by,
                descending=descending,
                offset=offset,
                limit=limit,
            )

    def count(self, profile_id: str, *, view: str = "active") -> int:
        """Count profile-owned reminders in one view."""
        with self._sessions() as session:
            return self._repository.count(session, profile_id, view=view)

    def count_due_today(self, profile_id: str, *, timezone_id: str | None = None) -> int:
        """Count incomplete reminders due by the end of the current local day."""
        zone_id = timezone_id or system_timezone_id()
        resolution = resolve_timezone(zone_id)
        today = datetime.now(resolution.tzinfo).date()
        _start, end = local_date_bounds_utc(today, zone_id)
        with self._sessions() as session:
            return self._repository.count_due_through(session, profile_id, through_utc=end)

    def complete(self, profile_id: str, reminder_id: int) -> Reminder | None:
        """Complete a one-shot reminder or advance a repeating reminder."""
        now = self._now_provider()
        with self._sessions.begin() as session:
            reminder = self._repository.get(session, profile_id, reminder_id)
            if reminder is None or reminder.is_completed:
                return None
            rule = self._repository.recurrence_of(reminder)
            next_due = None
            if rule.repeats:
                next_due = next_occurrence(
                    local_year=reminder.local_year,
                    local_month=reminder.local_month,
                    local_day=reminder.local_day,
                    local_hour=reminder.local_hour,
                    local_minute=reminder.local_minute,
                    timezone_id=reminder.timezone_id,
                    recurrence=rule,
                    after_utc=max(now, reminder.due_at_utc),
                )
            updated = self._repository.complete(
                session, profile_id, reminder_id, now_utc=now, next_due=next_due
            )
            if updated is None:
                return None
            self._record(
                session,
                profile_id,
                "reminder.completed",
                reminder_id,
                {"frequency": rule.frequency},
                now,
            )
            return updated

    def snooze(self, profile_id: str, reminder_id: int, minutes: int) -> Reminder | None:
        """Postpone notification for a supported number of minutes."""
        if minutes not in SNOOZE_MINUTES:
            raise ReminderValidationError("Snooze duration is not supported.")
        now = self._now_provider()
        until = now + (minutes * 60)
        with self._sessions.begin() as session:
            updated = self._repository.snooze(
                session, profile_id, reminder_id, until_utc=until, now_utc=now
            )
            if updated is None:
                return None
            self._record(
                session,
                profile_id,
                "reminder.snoozed",
                reminder_id,
                {"snooze_minutes": minutes},
                now,
            )
            return updated

    def soft_delete(self, profile_id: str, reminder_id: int) -> bool:
        """Move one reminder to trash and record the event."""
        now = self._now_provider()
        with self._sessions.begin() as session:
            deleted = self._repository.soft_delete(session, profile_id, reminder_id, now_utc=now)
            if not deleted:
                return False
            self._record(session, profile_id, "reminder.deleted", reminder_id, None, now)
            return True

    def restore(self, profile_id: str, reminder_id: int) -> bool:
        """Restore one trashed reminder."""
        now = self._now_provider()
        with self._sessions.begin() as session:
            restored = self._repository.restore(session, profile_id, reminder_id, now_utc=now)
            if not restored:
                return False
            self._record(session, profile_id, "reminder.restored", reminder_id, None, now)
            return True

    def permanently_delete(self, profile_id: str, reminder_id: int) -> bool:
        """Permanently remove one trashed reminder."""
        with self._sessions.begin() as session:
            return self._repository.permanently_delete(session, profile_id, reminder_id)

    def due_notifications(self, profile_id: str) -> list[Reminder]:
        """Return reminders that should notify at the current instant."""
        now = self._now_provider()
        with self._sessions() as session:
            return self._repository.list_due_notifications(session, profile_id, now_utc=now)

    def mark_notified(self, profile_id: str, reminder_id: int) -> Reminder | None:
        """Record a successful notification attempt for the current due instant."""
        now = self._now_provider()
        with self._sessions.begin() as session:
            updated = self._repository.mark_notified(session, profile_id, reminder_id, now_utc=now)
            if updated is None:
                return None
            self._record(session, profile_id, "reminder.notified", reminder_id, None, now)
            return updated

    def list_recent_activity(self, profile_id: str, *, limit: int = 20) -> list[ActivityLog]:
        """Return recent non-sensitive activity events for one profile."""
        with self._sessions() as session:
            return self._activity.list_recent(session, profile_id, limit=limit)

    def purge_expired_activity(self) -> int:
        """Delete activity rows older than the configured retention window."""
        now = self._now_provider()
        with self._sessions.begin() as session:
            return self._activity.purge_expired(
                session, retention_days=self._retention_days, now_utc=now
            )

    def _record(
        self,
        session: Session,
        profile_id: str,
        event_type: str,
        entity_id: int,
        metadata: dict[str, str | int | bool] | None,
        now: int,
    ) -> None:
        self._activity.record(
            session,
            profile_id,
            ActivityEventDraft(
                event_type=event_type,
                entity_type="reminder",
                entity_id=entity_id,
                metadata=metadata,
            ),
            created_at_utc=now,
        )


def local_today(timezone_id: str | None = None) -> date:
    """Return today's date in the requested or system timezone."""
    zone_id = timezone_id or system_timezone_id()
    return datetime.now(resolve_timezone(zone_id).tzinfo).date()
