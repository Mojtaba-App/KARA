"""Non-sensitive activity event types and retention bounds."""

from __future__ import annotations

import json
from dataclasses import dataclass

DEFAULT_ACTIVITY_RETENTION_DAYS = 90
MIN_ACTIVITY_RETENTION_DAYS = 1
MAX_ACTIVITY_RETENTION_DAYS = 3650
ACTIVITY_EVENT_TYPES = frozenset(
    {
        "reminder.created",
        "reminder.updated",
        "reminder.completed",
        "reminder.snoozed",
        "reminder.deleted",
        "reminder.restored",
        "reminder.notified",
    }
)
ACTIVITY_ENTITY_TYPES = frozenset({"reminder"})


class ActivityValidationError(ValueError):
    """Raised when an activity event violates a domain invariant."""


@dataclass(frozen=True, slots=True)
class ActivityEventDraft:
    """Minimal activity payload that never includes reminder titles or descriptions."""

    event_type: str
    entity_type: str
    entity_id: int
    metadata: dict[str, str | int | bool] | None = None

    def __post_init__(self) -> None:
        if self.event_type not in ACTIVITY_EVENT_TYPES:
            raise ActivityValidationError("Unsupported activity event type.")
        if self.entity_type not in ACTIVITY_ENTITY_TYPES:
            raise ActivityValidationError("Unsupported activity entity type.")
        if type(self.entity_id) is not int or self.entity_id <= 0:
            raise ActivityValidationError("Activity entity id must be a positive integer.")
        metadata = self.metadata or {}
        if not isinstance(metadata, dict):
            raise ActivityValidationError("Activity metadata must be an object.")
        allowed = {"frequency", "snooze_minutes", "notify_enabled"}
        if set(metadata) - allowed:
            raise ActivityValidationError("Activity metadata contains unsupported keys.")
        object.__setattr__(self, "metadata", dict(metadata))

    def metadata_json(self) -> str:
        """Serialize validated metadata without personal reminder content."""
        return json.dumps(self.metadata or {}, ensure_ascii=True, separators=(",", ":"))


def validate_retention_days(value: int) -> int:
    """Return a retention window inside the supported inclusive range."""
    if (
        type(value) is not int
        or not MIN_ACTIVITY_RETENTION_DAYS <= value <= MAX_ACTIVITY_RETENTION_DAYS
    ):
        raise ActivityValidationError("Activity retention must be between 1 and 3650 days.")
    return value
