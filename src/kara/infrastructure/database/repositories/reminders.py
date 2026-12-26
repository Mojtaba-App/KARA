"""Profile-scoped reminder persistence with due, snooze, and completion queries."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kara.domain.reminders import (
    REMINDER_SORT_FIELDS,
    REMINDER_VIEWS,
    RecurrenceRule,
    ReminderDraft,
    ResolvedDue,
    effective_due_utc,
    recurrence_for_due,
    resolve_due,
)
from kara.infrastructure.database.models.profile import Profile
from kara.infrastructure.database.models.reminder import Reminder


def _utc_now_seconds() -> int:
    return int(datetime.now(UTC).timestamp())


class ReminderRepository:
    """Database operations that always require a profile id and a caller transaction."""

    _SORT_COLUMNS = {
        "due": (Reminder.due_at_utc, Reminder.id),
        "title": (Reminder.title_normalized, Reminder.id),
        "created": (Reminder.created_at_utc, Reminder.id),
        "updated": (Reminder.updated_at_utc, Reminder.id),
    }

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

    @staticmethod
    def _apply_resolved(reminder: Reminder, draft: ReminderDraft, resolved: ResolvedDue) -> None:
        recurrence = recurrence_for_due(draft.recurrence, resolved)
        reminder.title = draft.title
        reminder.title_normalized = draft.title_normalized
        reminder.description = draft.description
        reminder.due_at_utc = resolved.due_at_utc
        reminder.timezone_id = resolved.timezone_id
        reminder.local_year = resolved.local_year
        reminder.local_month = resolved.local_month
        reminder.local_day = resolved.local_day
        reminder.local_hour = resolved.local_hour
        reminder.local_minute = resolved.local_minute
        reminder.recurrence_json = recurrence.to_json()
        reminder.notify_enabled = draft.notify_enabled
        reminder.snoozed_until_utc = None
        reminder.last_notified_at_utc = None

    def create(
        self,
        session: Session,
        profile_id: str,
        draft: ReminderDraft,
        *,
        now_utc: int | None = None,
    ) -> Reminder:
        """Add and flush a reminder; the caller owns commit/rollback."""
        self._require_active_profile(session, profile_id)
        resolved = resolve_due(draft.due)
        now = now_utc if now_utc is not None else _utc_now_seconds()
        reminder = Reminder(
            profile_id=profile_id,
            created_at_utc=now,
            updated_at_utc=now,
            is_completed=False,
            completed_at_utc=None,
            deleted_at_utc=None,
            title="",
            title_normalized="",
            description="",
            due_at_utc=0,
            timezone_id=resolved.timezone_id,
            local_year=resolved.local_year,
            local_month=resolved.local_month,
            local_day=resolved.local_day,
            local_hour=resolved.local_hour,
            local_minute=resolved.local_minute,
            recurrence_json=draft.recurrence.to_json(),
        )
        self._apply_resolved(reminder, draft, resolved)
        session.add(reminder)
        session.flush()
        return reminder

    def update(
        self,
        session: Session,
        profile_id: str,
        reminder_id: int,
        draft: ReminderDraft,
        *,
        now_utc: int | None = None,
    ) -> Reminder | None:
        """Replace editable fields for one active reminder."""
        reminder = self.get(session, profile_id, reminder_id)
        if reminder is None:
            return None
        resolved = resolve_due(draft.due)
        self._apply_resolved(reminder, draft, resolved)
        reminder.is_completed = False
        reminder.completed_at_utc = None
        reminder.updated_at_utc = now_utc if now_utc is not None else _utc_now_seconds()
        session.flush()
        return reminder

    def get(
        self,
        session: Session,
        profile_id: str,
        reminder_id: int,
        *,
        include_deleted: bool = False,
    ) -> Reminder | None:
        """Return one profile-owned reminder, optionally including trash."""
        self._require_active_profile(session, profile_id)
        statement = select(Reminder).where(
            Reminder.profile_id == profile_id,
            Reminder.id == reminder_id,
        )
        if not include_deleted:
            statement = statement.where(Reminder.deleted_at_utc.is_(None))
        return session.scalar(statement)

    def list_reminders(
        self,
        session: Session,
        profile_id: str,
        *,
        query: str = "",
        view: str = "active",
        sort_by: str = "due",
        descending: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Reminder]:
        """Return a bounded, profile-scoped reminder page."""
        self._require_active_profile(session, profile_id)
        if view not in REMINDER_VIEWS:
            raise ValueError("Unsupported reminder view.")
        if sort_by not in REMINDER_SORT_FIELDS:
            raise ValueError("Unsupported reminder sort field.")
        statement = select(Reminder).where(Reminder.profile_id == profile_id)
        statement = self._apply_view(statement, view)
        cleaned = query.strip()
        if cleaned:
            statement = statement.where(
                Reminder.title_normalized.contains(cleaned.casefold(), autoescape=True)
            )
        columns = self._SORT_COLUMNS[sort_by]
        order = tuple(column.desc() if descending else column.asc() for column in columns)
        statement = statement.order_by(*order).offset(max(0, offset)).limit(max(1, min(limit, 100)))
        return list(session.scalars(statement))

    def count(
        self,
        session: Session,
        profile_id: str,
        *,
        view: str = "active",
    ) -> int:
        """Count profile-owned reminders in one view."""
        self._require_active_profile(session, profile_id)
        if view not in REMINDER_VIEWS:
            raise ValueError("Unsupported reminder view.")
        statement = (
            select(func.count()).select_from(Reminder).where(Reminder.profile_id == profile_id)
        )
        statement = self._apply_view(statement, view)
        return int(session.scalar(statement) or 0)

    def count_due_through(
        self,
        session: Session,
        profile_id: str,
        *,
        through_utc: int,
    ) -> int:
        """Count incomplete reminders whose effective due is at or before ``through_utc``."""
        self._require_active_profile(session, profile_id)
        reminders = session.scalars(
            select(Reminder).where(
                Reminder.profile_id == profile_id,
                Reminder.deleted_at_utc.is_(None),
                Reminder.is_completed.is_(False),
            )
        )
        return sum(
            1
            for reminder in reminders
            if effective_due_utc(reminder.due_at_utc, reminder.snoozed_until_utc) <= through_utc
        )

    def list_due_notifications(
        self,
        session: Session,
        profile_id: str,
        *,
        now_utc: int,
    ) -> list[Reminder]:
        """Return incomplete reminders that should notify at ``now_utc``."""
        self._require_active_profile(session, profile_id)
        reminders = list(
            session.scalars(
                select(Reminder).where(
                    Reminder.profile_id == profile_id,
                    Reminder.deleted_at_utc.is_(None),
                    Reminder.is_completed.is_(False),
                    Reminder.notify_enabled.is_(True),
                )
            )
        )
        due: list[Reminder] = []
        for reminder in reminders:
            effective = effective_due_utc(reminder.due_at_utc, reminder.snoozed_until_utc)
            if effective > now_utc:
                continue
            if (
                reminder.last_notified_at_utc is not None
                and reminder.last_notified_at_utc >= effective
            ):
                continue
            due.append(reminder)
        due.sort(
            key=lambda item: (
                effective_due_utc(item.due_at_utc, item.snoozed_until_utc),
                item.id,
            )
        )
        return due

    def mark_notified(
        self,
        session: Session,
        profile_id: str,
        reminder_id: int,
        *,
        now_utc: int,
    ) -> Reminder | None:
        """Record that a due notification was attempted for the current effective due."""
        reminder = self.get(session, profile_id, reminder_id)
        if reminder is None:
            return None
        reminder.last_notified_at_utc = now_utc
        reminder.updated_at_utc = now_utc
        session.flush()
        return reminder

    def complete(
        self,
        session: Session,
        profile_id: str,
        reminder_id: int,
        *,
        now_utc: int,
        next_due: ResolvedDue | None = None,
    ) -> Reminder | None:
        """Complete a one-shot reminder or advance a repeating reminder."""
        reminder = self.get(session, profile_id, reminder_id)
        if reminder is None or reminder.is_completed:
            return None
        reminder.snoozed_until_utc = None
        reminder.last_notified_at_utc = None
        reminder.updated_at_utc = now_utc
        if next_due is None:
            reminder.is_completed = True
            reminder.completed_at_utc = now_utc
        else:
            reminder.is_completed = False
            reminder.completed_at_utc = None
            reminder.due_at_utc = next_due.due_at_utc
            reminder.local_year = next_due.local_year
            reminder.local_month = next_due.local_month
            reminder.local_day = next_due.local_day
            reminder.local_hour = next_due.local_hour
            reminder.local_minute = next_due.local_minute
        session.flush()
        return reminder

    def snooze(
        self,
        session: Session,
        profile_id: str,
        reminder_id: int,
        *,
        until_utc: int,
        now_utc: int,
    ) -> Reminder | None:
        """Postpone notification until ``until_utc`` without changing the stored due."""
        reminder = self.get(session, profile_id, reminder_id)
        if reminder is None or reminder.is_completed:
            return None
        reminder.snoozed_until_utc = until_utc
        reminder.last_notified_at_utc = None
        reminder.updated_at_utc = now_utc
        session.flush()
        return reminder

    def soft_delete(
        self,
        session: Session,
        profile_id: str,
        reminder_id: int,
        *,
        now_utc: int | None = None,
    ) -> bool:
        """Move one reminder to trash."""
        reminder = self.get(session, profile_id, reminder_id)
        if reminder is None:
            return False
        now = now_utc if now_utc is not None else _utc_now_seconds()
        reminder.deleted_at_utc = now
        reminder.updated_at_utc = now
        session.flush()
        return True

    def restore(
        self,
        session: Session,
        profile_id: str,
        reminder_id: int,
        *,
        now_utc: int | None = None,
    ) -> bool:
        """Restore one trashed reminder."""
        reminder = self.get(session, profile_id, reminder_id, include_deleted=True)
        if reminder is None or reminder.deleted_at_utc is None:
            return False
        reminder.deleted_at_utc = None
        reminder.updated_at_utc = now_utc if now_utc is not None else _utc_now_seconds()
        session.flush()
        return True

    def permanently_delete(self, session: Session, profile_id: str, reminder_id: int) -> bool:
        """Remove one trashed reminder."""
        reminder = self.get(session, profile_id, reminder_id, include_deleted=True)
        if reminder is None or reminder.deleted_at_utc is None:
            return False
        session.delete(reminder)
        session.flush()
        return True

    @staticmethod
    def recurrence_of(reminder: Reminder) -> RecurrenceRule:
        """Parse the stored recurrence document for one reminder."""
        return RecurrenceRule.from_json(reminder.recurrence_json)

    @staticmethod
    def _apply_view(statement, view: str):
        if view == "trash":
            return statement.where(Reminder.deleted_at_utc.is_not(None))
        statement = statement.where(Reminder.deleted_at_utc.is_(None))
        if view == "completed":
            return statement.where(Reminder.is_completed.is_(True))
        return statement.where(Reminder.is_completed.is_(False))
