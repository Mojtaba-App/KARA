"""Local profile identity rules, distinct from operating-system accounts."""

from __future__ import annotations

from kara.domain.contacts import normalize_label

MAX_PROFILE_NAME_LENGTH = 80


class ProfileValidationError(ValueError):
    """Raised when a local profile name or ownership rule is invalid."""


def validate_profile_name(name: str) -> tuple[str, str]:
    """Return a trimmed display name and its normalized comparison form."""
    cleaned = name.strip()
    if not cleaned or len(cleaned) > MAX_PROFILE_NAME_LENGTH:
        raise ProfileValidationError("نام پروفایل باید بین ۱ تا ۸۰ نویسه باشد.")
    return cleaned, normalize_label(cleaned)
