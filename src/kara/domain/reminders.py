"""Reminder values, recurrence grammar, and timezone/DST resolution."""

from __future__ import annotations

import calendar
import json
import unicodedata
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import jdatetime

from kara.domain.contacts import normalize_label

MAX_TITLE_LENGTH = 200
MAX_DESCRIPTION_LENGTH = 10_000
MAX_TIMEZONE_ID_LENGTH = 64
RECURRENCE_SCHEMA_VERSION = 1
RECURRENCE_FREQUENCIES = frozenset({"none", "daily", "weekly", "monthly"})
REMINDER_VIEWS = frozenset({"active", "completed", "trash"})
REMINDER_SORT_FIELDS = frozenset({"due", "title", "created", "updated"})
SNOOZE_MINUTES = frozenset({5, 10, 15, 30, 60})
CALENDAR_KINDS = frozenset({"persian", "gregorian"})
DEFAULT_TIMEZONE_ID = "UTC"
COMMON_TIMEZONE_IDS = (
    "Asia/Tehran",
    "UTC",
    "Europe/London",
    "Europe/Berlin",
    "America/New_York",
    "Asia/Dubai",
    "Asia/Tokyo",
)
_WINDOWS_TIMEZONE_IDS = {
    "Iran Standard Time": "Asia/Tehran",
    "UTC": "UTC",
    "GMT Standard Time": "Europe/London",
    "W. Europe Standard Time": "Europe/Berlin",
    "Eastern Standard Time": "America/New_York",
    "Arabian Standard Time": "Asia/Dubai",
    "Tokyo Standard Time": "Asia/Tokyo",
}
_MAX_INTERVAL = {"none": 1, "daily": 365, "weekly": 52, "monthly": 24}
_GAP_SEARCH_MINUTES = 180


class ReminderValidationError(ValueError):
    """Raised when reminder input violates a domain invariant."""


@dataclass(frozen=True, slots=True)
class TimezoneResolution:
    """Resolved timezone plus whether the stored IANA identifier was available."""

    timezone_id: str
    tzinfo: tzinfo
    available: bool


@dataclass(frozen=True, slots=True)
class RecurrenceRule:
    """Versioned recurrence intent stored independently of any one UTC instant."""

    frequency: str = "none"
    interval: int = 1
    anchor_day: int | None = None
    anchor_weekday: int | None = None
    schema_version: int = RECURRENCE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != RECURRENCE_SCHEMA_VERSION:
            raise ReminderValidationError("Unsupported recurrence schema version.")
        if self.frequency not in RECURRENCE_FREQUENCIES:
            raise ReminderValidationError("Unsupported recurrence frequency.")
        if type(self.interval) is not int or self.interval < 1:
            raise ReminderValidationError("Recurrence interval must be a positive integer.")
        if self.interval > _MAX_INTERVAL[self.frequency]:
            raise ReminderValidationError("Recurrence interval is outside the supported range.")
        if self.frequency == "none" and self.interval != 1:
            raise ReminderValidationError("A non-repeating reminder must use interval 1.")
        if self.anchor_day is not None and not 1 <= self.anchor_day <= 31:
            raise ReminderValidationError("Monthly anchor day must be between 1 and 31.")
        if self.anchor_weekday is not None and not 0 <= self.anchor_weekday <= 6:
            raise ReminderValidationError("Weekly anchor weekday must be between 0 and 6.")

    @property
    def repeats(self) -> bool:
        """Return whether completing this reminder should schedule another occurrence."""
        return self.frequency != "none"

    def to_json(self) -> str:
        """Serialize the validated rule as compact JSON."""
        payload = {
            "schema_version": self.schema_version,
            "frequency": self.frequency,
            "interval": self.interval,
            "anchor_day": self.anchor_day,
            "anchor_weekday": self.anchor_weekday,
        }
        return json.dumps(payload, ensure_ascii=True, separators=(",", ":"))

    @classmethod
    def from_json(cls, value: str) -> RecurrenceRule:
        """Parse stored recurrence JSON and reject unknown or malformed documents."""
        try:
            document = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ReminderValidationError("Recurrence data is not valid JSON.") from exc
        if not isinstance(document, dict):
            raise ReminderValidationError("Recurrence data must be a JSON object.")
        interval = document.get("interval", 0)
        schema_version = document.get("schema_version", 0)
        anchor_day = document.get("anchor_day")
        anchor_weekday = document.get("anchor_weekday")
        if type(interval) is not int or type(schema_version) is not int:
            raise ReminderValidationError("Recurrence numeric fields must be integers.")
        if anchor_day is not None and type(anchor_day) is not int:
            raise ReminderValidationError("Monthly anchor day must be an integer.")
        if anchor_weekday is not None and type(anchor_weekday) is not int:
            raise ReminderValidationError("Weekly anchor weekday must be an integer.")
        return cls(
            frequency=str(document.get("frequency", "")),
            interval=interval,
            anchor_day=anchor_day,
            anchor_weekday=anchor_weekday,
            schema_version=schema_version,
        )


@dataclass(frozen=True, slots=True)
class LocalDueInput:
    """User-entered local due date and time before UTC conversion."""

    calendar: str
    year: int
    month: int
    day: int
    hour: int
    minute: int
    timezone_id: str

    def __post_init__(self) -> None:
        if self.calendar not in CALENDAR_KINDS:
            raise ReminderValidationError("Calendar must be Persian or Gregorian.")
        if type(self.year) is not int or type(self.month) is not int or type(self.day) is not int:
            raise ReminderValidationError("Due date components must be integers.")
        if type(self.hour) is not int or type(self.minute) is not int:
            raise ReminderValidationError("Due time components must be integers.")
        if not 0 <= self.hour <= 23 or not 0 <= self.minute <= 59:
            raise ReminderValidationError("Due time must be a valid 24-hour clock value.")
        _validate_timezone_id(self.timezone_id)


@dataclass(frozen=True, slots=True)
class ResolvedDue:
    """Canonical due instant plus the local wall-time fields used for recurrence."""

    due_at_utc: int
    timezone_id: str
    local_year: int
    local_month: int
    local_day: int
    local_hour: int
    local_minute: int
    timezone_available: bool
    dst_adjusted: bool


@dataclass(frozen=True, slots=True)
class ReminderDraft:
    """Validated user-entered values for creating or updating a reminder."""

    title: str
    description: str
    due: LocalDueInput
    recurrence: RecurrenceRule = RecurrenceRule()
    notify_enabled: bool = True

    def __post_init__(self) -> None:
        title = _trimmed(self.title, "Title", MAX_TITLE_LENGTH, required=True)
        description = _trimmed(self.description, "Description", MAX_DESCRIPTION_LENGTH)
        object.__setattr__(self, "title", title)
        object.__setattr__(self, "description", description)
        if not isinstance(self.due, LocalDueInput):
            raise ReminderValidationError("A local due date and time are required.")
        if not isinstance(self.recurrence, RecurrenceRule):
            raise ReminderValidationError("A validated recurrence rule is required.")
        if type(self.notify_enabled) is not bool:
            raise ReminderValidationError("Notification preference must be a boolean.")

    @property
    def title_normalized(self) -> str:
        """Return the comparison form of the reminder title."""
        return normalize_label(self.title)


def resolve_timezone(timezone_id: str) -> TimezoneResolution:
    """Load an IANA timezone, falling back to UTC when the identifier is unavailable."""
    cleaned = _validate_timezone_id(timezone_id)
    try:
        return TimezoneResolution(cleaned, ZoneInfo(cleaned), True)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return TimezoneResolution(cleaned, UTC, False)


def system_timezone_id() -> str:
    """Return a best-effort IANA identifier for the current system timezone."""
    local_tz = datetime.now().astimezone().tzinfo
    key = getattr(local_tz, "key", None)
    if isinstance(key, str) and key:
        resolution = resolve_timezone(key)
        if resolution.available:
            return resolution.timezone_id
    windows_name = str(local_tz) if local_tz is not None else ""
    mapped = _WINDOWS_TIMEZONE_IDS.get(windows_name)
    if mapped is not None and resolve_timezone(mapped).available:
        return mapped
    if resolve_timezone("Asia/Tehran").available and windows_name.startswith("Iran"):
        return "Asia/Tehran"
    return DEFAULT_TIMEZONE_ID


def gregorian_date_from_input(due: LocalDueInput) -> date:
    """Convert a Persian or Gregorian local date into a Gregorian calendar date."""
    try:
        if due.calendar == "persian":
            converted = jdatetime.date(due.year, due.month, due.day).togregorian()
            return date(converted.year, converted.month, converted.day)
        return date(due.year, due.month, due.day)
    except (ValueError, OverflowError) as exc:
        raise ReminderValidationError("Due date is not a valid calendar date.") from exc


def resolve_due(due: LocalDueInput) -> ResolvedDue:
    """Map a local wall time to UTC using the documented DST gap/overlap policy."""
    local_date = gregorian_date_from_input(due)
    resolution = resolve_timezone(due.timezone_id)
    instant, adjusted = localize_wall_time(
        local_date.year,
        local_date.month,
        local_date.day,
        due.hour,
        due.minute,
        resolution.tzinfo,
    )
    local = instant.astimezone(resolution.tzinfo)
    return ResolvedDue(
        due_at_utc=int(instant.timestamp()),
        timezone_id=due.timezone_id,
        local_year=local.year,
        local_month=local.month,
        local_day=local.day,
        local_hour=local.hour,
        local_minute=local.minute,
        timezone_available=resolution.available,
        dst_adjusted=adjusted,
    )


def localize_wall_time(
    year: int,
    month: int,
    day: int,
    hour: int,
    minute: int,
    tz: tzinfo,
) -> tuple[datetime, bool]:
    """Attach a timezone to a naive local wall time.

    DST gap: the missing local time is shifted forward to the first valid instant.
    DST overlap: the earlier occurrence (``fold=0``) is chosen.
    """
    naive = datetime(year, month, day, hour, minute)
    first = naive.replace(tzinfo=tz, fold=0)
    if not _wall_time_matches(first, naive):
        probe = naive
        for _ in range(_GAP_SEARCH_MINUTES):
            probe += timedelta(minutes=1)
            candidate = probe.replace(tzinfo=tz, fold=0)
            if _wall_time_matches(candidate, probe):
                return candidate.astimezone(UTC), True
        raise ReminderValidationError("Local time could not be resolved across a DST gap.")
    return first.astimezone(UTC), False


def next_occurrence(
    *,
    local_year: int,
    local_month: int,
    local_day: int,
    local_hour: int,
    local_minute: int,
    timezone_id: str,
    recurrence: RecurrenceRule,
    after_utc: int,
) -> ResolvedDue:
    """Return the next repeating due instant strictly after ``after_utc``."""
    if not recurrence.repeats:
        raise ReminderValidationError("A non-repeating reminder has no next occurrence.")
    resolution = resolve_timezone(timezone_id)
    current = date(local_year, local_month, local_day)
    guard = 0
    while guard < 400:
        current = _advance_local_date(current, recurrence)
        instant, adjusted = localize_wall_time(
            current.year,
            current.month,
            current.day,
            local_hour,
            local_minute,
            resolution.tzinfo,
        )
        due_at_utc = int(instant.timestamp())
        if due_at_utc > after_utc:
            local = instant.astimezone(resolution.tzinfo)
            return ResolvedDue(
                due_at_utc=due_at_utc,
                timezone_id=timezone_id,
                local_year=local.year,
                local_month=local.month,
                local_day=local.day,
                local_hour=local.hour,
                local_minute=local.minute,
                timezone_available=resolution.available,
                dst_adjusted=adjusted,
            )
        guard += 1
    raise ReminderValidationError("The next recurrence could not be computed.")


def recurrence_for_due(rule: RecurrenceRule, resolved: ResolvedDue) -> RecurrenceRule:
    """Attach weekday/day-of-month anchors derived from the resolved local due date."""
    local = date(resolved.local_year, resolved.local_month, resolved.local_day)
    return RecurrenceRule(
        frequency=rule.frequency,
        interval=rule.interval,
        anchor_day=local.day if rule.frequency == "monthly" else None,
        anchor_weekday=local.weekday() if rule.frequency == "weekly" else None,
        schema_version=rule.schema_version,
    )


def parse_int_digits(value: str, field_name: str) -> int:
    """Parse an integer that may use Persian, Arabic, or Latin digits."""
    normalized = unicodedata.normalize("NFKC", value).strip()
    digits: list[str] = []
    for character in normalized:
        if character.isdecimal():
            digits.append(str(unicodedata.decimal(character)))
        elif character in {"+", "-"} and not digits:
            digits.append(character)
        elif character.isspace():
            continue
        else:
            raise ReminderValidationError(f"{field_name} must be an integer.")
    if not digits or digits in (["+"], ["-"]):
        raise ReminderValidationError(f"{field_name} must be an integer.")
    return int("".join(digits))


def effective_due_utc(due_at_utc: int, snoozed_until_utc: int | None) -> int:
    """Return the instant that currently governs due/notification checks."""
    if snoozed_until_utc is None:
        return due_at_utc
    return snoozed_until_utc


def local_date_bounds_utc(day: date, timezone_id: str) -> tuple[int, int]:
    """Return inclusive UTC epoch bounds for one local calendar day."""
    resolution = resolve_timezone(timezone_id)
    start, _ = localize_wall_time(day.year, day.month, day.day, 0, 0, resolution.tzinfo)
    next_day = day + timedelta(days=1)
    end, _ = localize_wall_time(
        next_day.year, next_day.month, next_day.day, 0, 0, resolution.tzinfo
    )
    return int(start.timestamp()), int(end.timestamp()) - 1


def format_local_due(
    due_at_utc: int,
    timezone_id: str,
    *,
    persian_calendar: bool = True,
    persian_numerals: bool = False,
) -> str:
    """Format a stored UTC instant in the reminder timezone for list display."""
    resolution = resolve_timezone(timezone_id)
    local = datetime.fromtimestamp(due_at_utc, UTC).astimezone(resolution.tzinfo)
    if persian_calendar:
        persian = jdatetime.datetime.fromgregorian(datetime=local)
        text = (
            f"{persian.year:04d}/{persian.month:02d}/{persian.day:02d} "
            f"{local.hour:02d}:{local.minute:02d}"
        )
    else:
        text = local.strftime("%Y/%m/%d %H:%M")
    if persian_numerals:
        return text.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
    return text


def _advance_local_date(current: date, recurrence: RecurrenceRule) -> date:
    if recurrence.frequency == "daily":
        return current + timedelta(days=recurrence.interval)
    if recurrence.frequency == "weekly":
        return current + timedelta(weeks=recurrence.interval)
    month_index = current.month - 1 + recurrence.interval
    year = current.year + month_index // 12
    month = month_index % 12 + 1
    anchor_day = recurrence.anchor_day or current.day
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(anchor_day, last_day))


def _wall_time_matches(aware: datetime, naive: datetime) -> bool:
    """Return whether the UTC round-trip preserves the requested local wall time."""
    local = aware.astimezone(UTC).astimezone(aware.tzinfo)
    return (
        local.year,
        local.month,
        local.day,
        local.hour,
        local.minute,
    ) == (naive.year, naive.month, naive.day, naive.hour, naive.minute)


def _validate_timezone_id(timezone_id: str) -> str:
    cleaned = timezone_id.strip()
    if not cleaned or len(cleaned) > MAX_TIMEZONE_ID_LENGTH:
        raise ReminderValidationError("Timezone identifier is missing or too long.")
    if any(character.isspace() for character in cleaned):
        raise ReminderValidationError("Timezone identifier cannot contain whitespace.")
    return cleaned


def _trimmed(value: str, field_name: str, maximum: int, *, required: bool = False) -> str:
    cleaned = value.strip()
    if required and not cleaned:
        raise ReminderValidationError(f"{field_name} cannot be empty.")
    if len(cleaned) > maximum:
        raise ReminderValidationError(f"{field_name} exceeds {maximum} characters.")
    return cleaned
