"""Reminder recurrence, Persian dates, timezone fallback, and DST policy tests."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from kara.domain.activity import (
    ActivityEventDraft,
    ActivityValidationError,
    validate_retention_days,
)
from kara.domain.reminders import (
    LocalDueInput,
    RecurrenceRule,
    ReminderDraft,
    ReminderValidationError,
    format_local_due,
    gregorian_date_from_input,
    localize_wall_time,
    next_occurrence,
    parse_int_digits,
    resolve_due,
    resolve_timezone,
)


def test_persian_digits_and_calendar_map_to_gregorian_utc() -> None:
    due = LocalDueInput(
        calendar="persian",
        year=parse_int_digits("۱۴۰۴", "Year"),
        month=parse_int_digits("۱۰", "Month"),
        day=parse_int_digits("۴", "Day"),
        hour=9,
        minute=30,
        timezone_id="Asia/Tehran",
    )
    gregorian = gregorian_date_from_input(due)
    resolved = resolve_due(due)

    assert (gregorian.year, gregorian.month, gregorian.day) == (2025, 12, 25)
    local = datetime.fromtimestamp(resolved.due_at_utc, UTC).astimezone(ZoneInfo("Asia/Tehran"))
    assert (local.year, local.month, local.day, local.hour, local.minute) == (2025, 12, 25, 9, 30)
    assert resolved.timezone_available is True


def test_unavailable_timezone_falls_back_to_utc() -> None:
    resolution = resolve_timezone("Not/A_Real_Zone")
    resolved = resolve_due(LocalDueInput("gregorian", 2026, 6, 1, 12, 0, "Not/A_Real_Zone"))

    assert resolution.available is False
    assert resolved.timezone_available is False
    local = datetime.fromtimestamp(resolved.due_at_utc, UTC)
    assert (local.hour, local.minute) == (12, 0)


def test_dst_gap_shifts_forward_to_first_valid_instant() -> None:
    tz = ZoneInfo("America/New_York")
    instant, adjusted = localize_wall_time(2026, 3, 8, 2, 30, tz)
    local = instant.astimezone(tz)

    assert adjusted is True
    assert (local.hour, local.minute) == (3, 0)


def test_dst_overlap_uses_earlier_occurrence() -> None:
    tz = ZoneInfo("America/New_York")
    instant, adjusted = localize_wall_time(2026, 11, 1, 1, 30, tz)
    earlier = datetime(2026, 11, 1, 1, 30, tzinfo=tz, fold=0).astimezone(UTC)
    later = datetime(2026, 11, 1, 1, 30, tzinfo=tz, fold=1).astimezone(UTC)

    assert adjusted is False
    assert instant == earlier
    assert instant != later


def test_monthly_recurrence_clamps_to_last_day_of_shorter_month() -> None:
    rule = RecurrenceRule(frequency="monthly", interval=1, anchor_day=31)
    nxt = next_occurrence(
        local_year=2026,
        local_month=1,
        local_day=31,
        local_hour=8,
        local_minute=0,
        timezone_id="UTC",
        recurrence=rule,
        after_utc=int(datetime(2026, 1, 31, 8, 0, tzinfo=UTC).timestamp()),
    )

    assert (nxt.local_year, nxt.local_month, nxt.local_day) == (2026, 2, 28)


def test_invalid_recurrence_and_empty_title_are_rejected() -> None:
    with pytest.raises(ReminderValidationError, match="frequency"):
        RecurrenceRule(frequency="yearly")
    with pytest.raises(ReminderValidationError, match="Title"):
        ReminderDraft(
            title="  ",
            description="",
            due=LocalDueInput("gregorian", 2026, 1, 1, 8, 0, "UTC"),
        )


def test_due_text_can_use_persian_numerals() -> None:
    due = resolve_due(LocalDueInput("gregorian", 2026, 3, 21, 9, 5, "UTC"))
    latin = format_local_due(due.due_at_utc, "UTC", persian_calendar=False)
    persian = format_local_due(due.due_at_utc, "UTC", persian_calendar=False, persian_numerals=True)
    assert "2026" in latin
    assert "۲۰۲۶" in persian
    assert "2026" not in persian


def test_activity_metadata_rejects_sensitive_keys() -> None:
    with pytest.raises(ActivityValidationError, match="unsupported"):
        ActivityEventDraft(
            event_type="reminder.created",
            entity_type="reminder",
            entity_id=1,
            metadata={"title": "secret"},
        )
    assert validate_retention_days(90) == 90
    with pytest.raises(ActivityValidationError):
        validate_retention_days(0)
