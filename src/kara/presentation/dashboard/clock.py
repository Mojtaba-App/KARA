"""Timezone-aware clock snapshots and Persian calendar presentation."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, tzinfo

import jdatetime

PERSIAN_MONTH_NAMES = (
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
)

PERSIAN_WEEKDAY_NAMES = (
    "شنبه",
    "یکشنبه",
    "دوشنبه",
    "سه‌شنبه",
    "چهارشنبه",
    "پنجشنبه",
    "جمعه",
)

_PERSIAN_DIGIT_TRANSLATION = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


@dataclass(frozen=True, slots=True)
class ClockPreferences:
    """Display-only clock options; no timezone or instant is persisted here."""

    use_24_hour: bool = True
    show_seconds: bool = False
    persian_numerals: bool = True


@dataclass(frozen=True, slots=True)
class ClockSnapshot:
    """One timezone-resolved instant with converted Persian calendar fields."""

    local_datetime: datetime
    persian_year: int
    persian_month: int
    persian_day: int
    persian_month_name: str
    persian_weekday: str


@dataclass(frozen=True, slots=True)
class ClockDisplay:
    """Formatted strings rendered by the dashboard clock widget."""

    time_text: str
    weekday_text: str
    persian_date_text: str
    gregorian_date_text: str


class DashboardClockService:
    """Convert aware instants using ``jdatetime`` and an explicit display zone."""

    def __init__(
        self,
        display_timezone: tzinfo | None = None,
        now_provider: Callable[[], datetime] | None = None,
    ) -> None:
        self._display_timezone = display_timezone
        self._now_provider = now_provider or (lambda: datetime.now(UTC))

    def snapshot(self, instant: datetime | None = None) -> ClockSnapshot:
        """Return a local snapshot; naive input is rejected rather than guessed."""
        source = instant if instant is not None else self._now_provider()
        if source.tzinfo is None or source.utcoffset() is None:
            raise ValueError("Dashboard clock input must be timezone-aware.")

        local = (
            source.astimezone(self._display_timezone)
            if self._display_timezone is not None
            else source.astimezone()
        )
        persian = jdatetime.datetime.fromgregorian(datetime=local)
        weekday_index = persian.weekday()
        if not 0 <= weekday_index < len(PERSIAN_WEEKDAY_NAMES):
            raise ValueError("Persian calendar returned an unsupported weekday.")
        return ClockSnapshot(
            local_datetime=local,
            persian_year=persian.year,
            persian_month=persian.month,
            persian_day=persian.day,
            persian_month_name=PERSIAN_MONTH_NAMES[persian.month - 1],
            persian_weekday=PERSIAN_WEEKDAY_NAMES[weekday_index],
        )

    def display(
        self,
        preferences: ClockPreferences | None = None,
        instant: datetime | None = None,
    ) -> ClockDisplay:
        """Format Persian and Gregorian dates, weekday, and 12/24-hour time."""
        selected_preferences = preferences if preferences is not None else ClockPreferences()
        snapshot = self.snapshot(instant)
        local = snapshot.local_datetime
        if selected_preferences.use_24_hour:
            time_text = f"{local.hour:02d}:{local.minute:02d}"
        else:
            hour = local.hour % 12 or 12
            period = "قبل‌ازظهر" if local.hour < 12 else "بعدازظهر"
            time_text = f"{hour:02d}:{local.minute:02d} {period}"
        if selected_preferences.show_seconds:
            period_separator = " " if not selected_preferences.use_24_hour else ""
            if selected_preferences.use_24_hour:
                time_text = f"{time_text}:{local.second:02d}"
            else:
                hour_text, period = time_text.rsplit(" ", maxsplit=1)
                time_text = f"{hour_text}:{local.second:02d}{period_separator}{period}"

        persian_date = (
            f"{snapshot.persian_day:02d} {snapshot.persian_month_name} {snapshot.persian_year:04d}"
        )
        gregorian_date = local.strftime("%Y/%m/%d")
        if selected_preferences.persian_numerals:
            time_text = _to_persian_numerals(time_text)
            persian_date = _to_persian_numerals(persian_date)
            gregorian_date = _to_persian_numerals(gregorian_date)

        return ClockDisplay(
            time_text=time_text,
            weekday_text=snapshot.persian_weekday,
            persian_date_text=persian_date,
            gregorian_date_text=gregorian_date,
        )


def to_persian_numerals(value: str) -> str:
    """Return ``value`` with Latin digits replaced by Persian digits."""
    return value.translate(_PERSIAN_DIGIT_TRANSLATION)


def _to_persian_numerals(value: str) -> str:
    return to_persian_numerals(value)
