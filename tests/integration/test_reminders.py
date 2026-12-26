"""Reminder persistence, recurrence advancement, due transitions, and activity tests."""

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from sqlalchemy import Engine

from kara.application.reminders.service import ReminderService
from kara.domain.reminders import LocalDueInput, RecurrenceRule, ReminderDraft
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.models.profile import Profile
from kara.infrastructure.database.repositories.profiles import ProfileRepository


def _draft(
    title: str = "جلسه",
    *,
    hour: int = 10,
    frequency: str = "none",
    notify: bool = True,
) -> ReminderDraft:
    return ReminderDraft(
        title=title,
        description="توضیح محرمانه",
        due=LocalDueInput("gregorian", 2026, 12, 25, hour, 0, "Asia/Tehran"),
        recurrence=RecurrenceRule(frequency=frequency),
        notify_enabled=notify,
    )


def _service_for(
    tmp_path: Path, now: int | None = None
) -> tuple[Engine, ReminderService, str, str, dict[str, int]]:
    engine = create_database_engine(tmp_path / "reminders.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    other_id = str(uuid4())
    with sessions.begin() as session:
        default_profile = ProfileRepository.ensure_default_profile(session)
        session.add(Profile(id=other_id, name="Separate", normalized_name="separate"))
    clock = {
        "now": now if now is not None else int(datetime(2026, 12, 25, 6, 0, tzinfo=UTC).timestamp())
    }
    service = ReminderService(sessions, now_provider=lambda: clock["now"])
    return engine, service, default_profile.id, other_id, clock


def test_reminder_survives_restart_and_stays_profile_scoped(tmp_path: Path) -> None:
    database_path = tmp_path / "persist.sqlite3"
    engine = create_database_engine(database_path)
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
        other_id = str(uuid4())
        session.add(Profile(id=other_id, name="Other", normalized_name="other"))
    service = ReminderService(sessions)
    created = service.save_reminder(profile.id, _draft())
    assert created is not None
    reminder_id = created.id
    engine.dispose()

    restarted = create_database_engine(database_path)
    try:
        upgrade_database(restarted)
        restored = ReminderService(create_session_factory(restarted))
        loaded = restored.get(profile.id, reminder_id)
        assert loaded is not None
        assert loaded.title == "جلسه"
        assert restored.get(other_id, reminder_id) is None
        events = restored.list_recent_activity(profile.id)
        assert events
        assert "توضیح محرمانه" not in events[0].metadata_json
        assert "جلسه" not in events[0].metadata_json
    finally:
        restarted.dispose()


def test_due_transition_notifies_once_then_snooze_and_complete(tmp_path: Path) -> None:
    due_utc = int(datetime(2026, 12, 25, 6, 30, tzinfo=UTC).timestamp())
    engine, service, owner_id, other_id, clock = _service_for(tmp_path, now=due_utc - 60)
    try:
        created = service.save_reminder(owner_id, _draft(hour=10))
        hidden = service.save_reminder(other_id, _draft("دیگر"))
        assert created is not None
        assert hidden is not None
        assert service.due_notifications(owner_id) == []

        clock["now"] = due_utc
        due = service.due_notifications(owner_id)
        assert [item.id for item in due] == [created.id]
        assert service.mark_notified(owner_id, created.id) is not None
        assert service.due_notifications(owner_id) == []

        snoozed = service.snooze(owner_id, created.id, 15)
        assert snoozed is not None
        assert snoozed.snoozed_until_utc == due_utc + 15 * 60
        assert service.due_notifications(owner_id) == []
        clock["now"] = due_utc + 15 * 60
        assert [item.id for item in service.due_notifications(owner_id)] == [created.id]

        completed = service.complete(owner_id, created.id)
        assert completed is not None
        assert completed.is_completed is True
        assert service.count(owner_id, view="active") == 0
        assert service.count(owner_id, view="completed") == 1
        assert service.get(other_id, created.id) is None
    finally:
        engine.dispose()


def test_repeating_complete_advances_and_trash_restore_are_profile_scoped(tmp_path: Path) -> None:
    now = int(datetime(2026, 12, 25, 7, 0, tzinfo=UTC).timestamp())
    engine, service, owner_id, other_id, _clock = _service_for(tmp_path, now=now)
    try:
        created = service.save_reminder(owner_id, _draft(frequency="daily"))
        assert created is not None
        first_due = created.due_at_utc
        advanced = service.complete(owner_id, created.id)
        assert advanced is not None
        assert advanced.is_completed is False
        assert advanced.due_at_utc > first_due
        assert service.soft_delete(owner_id, created.id)
        assert service.get(owner_id, created.id) is None
        assert service.get(other_id, created.id, include_deleted=True) is None
        assert service.restore(owner_id, created.id)
        assert service.soft_delete(owner_id, created.id)
        assert service.permanently_delete(owner_id, created.id)
        assert service.get(owner_id, created.id, include_deleted=True) is None
    finally:
        engine.dispose()


def test_reminder_search_treats_like_wildcards_as_literals(tmp_path: Path) -> None:
    engine, service, owner_id, _other_id, _clock = _service_for(tmp_path)
    try:
        service.save_reminder(owner_id, _draft("جلسه"))
        service.save_reminder(owner_id, _draft("100% آماده", hour=11))
        matches = service.list_reminders(owner_id, query="%")
        assert [item.title for item in matches] == ["100% آماده"]
    finally:
        engine.dispose()


def test_activity_retention_purges_expired_rows(tmp_path: Path) -> None:
    now = int(datetime(2026, 12, 25, 12, 0, tzinfo=UTC).timestamp())
    engine, service, owner_id, _other_id, clock = _service_for(tmp_path, now=now)
    try:
        service.set_retention_days(1)
        created = service.save_reminder(owner_id, _draft())
        assert created is not None
        clock["now"] = now + 2 * 86_400
        deleted = service.purge_expired_activity()
        assert deleted >= 1
        assert service.list_recent_activity(owner_id) == []
    finally:
        engine.dispose()
