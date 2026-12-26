"""Notification adapter capability and fallback tests."""

from kara.infrastructure.platform.notifications import (
    CompositeNotificationAdapter,
    RecordingNotificationAdapter,
    UnsupportedNotificationAdapter,
)


def test_unsupported_adapter_reports_capability_without_delivery() -> None:
    adapter = UnsupportedNotificationAdapter("No tray on this platform.")

    capability = adapter.capability()
    result = adapter.notify("عنوان", "متن")

    assert capability.supported is False
    assert capability.channel == "unsupported"
    assert result.delivered is False
    assert result.reason == "No tray on this platform."


def test_composite_adapter_falls_back_when_os_notifications_are_unsupported() -> None:
    fallback = RecordingNotificationAdapter()
    adapter = CompositeNotificationAdapter(UnsupportedNotificationAdapter(), fallback)

    result = adapter.notify("یادآوری", "۱۰:۰۰")

    assert result.delivered is True
    assert result.fallback_used is True
    assert fallback.messages == [("یادآوری", "۱۰:۰۰")]
