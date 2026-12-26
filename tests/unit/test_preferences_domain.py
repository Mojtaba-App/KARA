"""Preference schema, defaults, and import validation tests."""

import pytest

from kara.domain.preferences import (
    DEFAULT_PREFERENCES,
    PreferenceValidationError,
    export_document,
    import_document,
    preference_set_from_mapping,
    validate_preference_value,
)
from kara.domain.shortcuts import (
    ShortcutValidationError,
    default_shortcut_map,
    detect_conflicts,
    validate_sequence,
    validate_shortcut_map,
)


def test_default_preferences_round_trip_through_export_document() -> None:
    document = export_document(DEFAULT_PREFERENCES)
    restored = import_document(document)

    assert restored.theme == "system"
    assert restored.sidebar_width == 232
    assert restored.shortcuts == default_shortcut_map()
    assert restored.engagement_notifications_enabled is True
    assert restored.engagement_notifications_per_hour == 3


def test_unknown_or_invalid_preference_values_are_rejected() -> None:
    with pytest.raises(PreferenceValidationError):
        validate_preference_value("appearance.theme", "ultraviolet")
    with pytest.raises(PreferenceValidationError):
        validate_preference_value("appearance.accent", "blue")
    with pytest.raises(PreferenceValidationError):
        preference_set_from_mapping({"unknown.key": True})
    with pytest.raises(PreferenceValidationError):
        import_document({"schema_version": 99, "preferences": {}})
    with pytest.raises(PreferenceValidationError):
        validate_preference_value("notifications.engagement_per_hour", 0)
    with pytest.raises(PreferenceValidationError):
        validate_preference_value("notifications.engagement_per_hour", 5)
    restored = preference_set_from_mapping({})
    assert restored.engagement_notifications_enabled is True
    assert restored.engagement_notifications_per_hour == 3


def test_shortcut_sequences_detect_conflicts_and_normalize_modifiers() -> None:
    assert validate_sequence("ctrl+f") == "Ctrl+F"
    mapping = default_shortcut_map()
    mapping["nav.contacts"] = "Ctrl+1"
    with pytest.raises(ShortcutValidationError, match="یکسان"):
        detect_conflicts(mapping)
    with pytest.raises(ShortcutValidationError):
        validate_shortcut_map({"missing.action": "Ctrl+9"})
