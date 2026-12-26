"""Persian calendar and clock presentation tests."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from kara.presentation.dashboard.clock import (
    ClockPreferences,
    DashboardClockService,
)


def test_persian_new_year_boundary_is_converted_by_jdatetime() -> None:
    service = DashboardClockService(display_timezone=UTC)
    before = service.snapshot(datetime(2024, 3, 19, 12, tzinfo=UTC))
    new_year = service.snapshot(datetime(2024, 3, 20, 12, tzinfo=UTC))

    assert (before.persian_year, before.persian_month, before.persian_day) == (1402, 12, 29)
    assert (new_year.persian_year, new_year.persian_month, new_year.persian_day) == (
        1403,
        1,
        1,
    )
    assert new_year.persian_weekday == "چهارشنبه"


def test_persian_leap_day_boundary_is_converted_by_jdatetime() -> None:
    service = DashboardClockService(display_timezone=UTC)
    leap_day = service.snapshot(datetime(2025, 3, 20, 12, tzinfo=UTC))

    assert (leap_day.persian_year, leap_day.persian_month, leap_day.persian_day) == (
        1403,
        12,
        30,
    )


def test_explicit_display_timezone_can_cross_calendar_boundary() -> None:
    tehran_offset = timezone(timedelta(hours=3, minutes=30))
    service = DashboardClockService(display_timezone=tehran_offset)
    snapshot = service.snapshot(datetime(2024, 3, 19, 21, tzinfo=UTC))

    assert snapshot.local_datetime.hour == 0
    assert (snapshot.persian_year, snapshot.persian_month, snapshot.persian_day) == (
        1403,
        1,
        1,
    )


def test_naive_datetime_is_rejected() -> None:
    service = DashboardClockService(display_timezone=UTC)

    with pytest.raises(ValueError, match="timezone-aware"):
        service.snapshot(datetime(2024, 3, 20, 12))


def test_clock_format_supports_12_24_hour_and_persian_numerals() -> None:
    service = DashboardClockService(display_timezone=UTC)
    instant = datetime(2024, 3, 20, 15, 4, 5, tzinfo=UTC)

    persian_24 = service.display(ClockPreferences(True, True, True), instant)
    latin_12 = service.display(ClockPreferences(False, True, False), instant)

    assert persian_24.time_text == "۱۵:۰۴:۰۵"
    assert persian_24.persian_date_text == "۰۱ فروردین ۱۴۰۳"
    assert persian_24.gregorian_date_text == "۲۰۲۴/۰۳/۲۰"
    assert latin_12.time_text == "03:04:05 بعدازظهر"
