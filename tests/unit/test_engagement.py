"""Care-notification cadence and message selection tests."""

import pytest

from kara.presentation.engagement import (
    EngagementContext,
    eligible_engagement_messages,
    engagement_interval_ms,
    select_engagement_message,
)


def test_engagement_interval_splits_the_hour_by_cadence() -> None:
    assert engagement_interval_ms(1) == 3_600_000
    assert engagement_interval_ms(3) == 1_200_000
    assert engagement_interval_ms(4) == 900_000
    with pytest.raises(ValueError):
        engagement_interval_ms(0)


def test_care_messages_rotate_and_skip_irrelevant_prompts() -> None:
    locked = EngagementContext(lock_enabled=True, incomplete_reminders=0)
    options = eligible_engagement_messages(locked)
    assert "برای امنیت بهتر رمز عبور بگذارید." not in options
    assert "یادآوری‌ها را کامل کردی؟" not in options
    assert "یادداشت‌ها را ذخیره کردی؟" in options
    assert "همه چیز را ذخیره کردی؟" in options

    open_work = EngagementContext(lock_enabled=False, incomplete_reminders=2)
    first = select_engagement_message(open_work)
    second = select_engagement_message(open_work, first)
    assert first != second
    assert "برای امنیت بهتر رمز عبور بگذارید." in eligible_engagement_messages(open_work)
    assert "یادآوری‌ها را کامل کردی؟" in eligible_engagement_messages(open_work)


def test_unsaved_notes_prefer_the_save_reminder() -> None:
    context = EngagementContext(notes_unsaved=True, incomplete_reminders=3)
    assert select_engagement_message(context, "همه چیز را ذخیره کردی؟") == (
        "یادداشت‌ها را ذخیره کردی؟"
    )
