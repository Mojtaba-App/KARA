"""Contact values, validation, and country-neutral comparison normalization."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

MAX_NAME_LENGTH = 100
MAX_ORGANIZATION_LENGTH = 160
MAX_DEPARTMENT_LENGTH = 120
MAX_JOB_TITLE_LENGTH = 120
MAX_PHONE_LENGTH = 80
MAX_EXTENSION_LENGTH = 32
MAX_EMAIL_LENGTH = 320
MAX_ADDRESS_LENGTH = 10_000
MAX_DESCRIPTION_LENGTH = 50_000
MAX_CUSTOM_FIELD_VALUE_LENGTH = 10_000
CUSTOM_FIELD_KINDS = frozenset({"text", "email", "phone", "date", "number", "boolean"})


class ContactValidationError(ValueError):
    """Raised when contact input violates a domain invariant."""


@dataclass(frozen=True, slots=True)
class DuplicateMatchRules:
    """Explicit duplicate candidate signals; matching never merges records."""

    match_phone: bool = True
    match_email: bool = True
    match_name_and_organization: bool = True


def normalize_phone(value: str | None) -> str:
    """Return a comparison form without changing the user-entered phone string.

    Persian, Arabic, and other Unicode decimal digits are normalized to ASCII.
    Presentation punctuation and whitespace are omitted, a leading plus is
    retained, and letters are retained case-insensitively for vanity numbers.
    No country prefix or E.164 validity is inferred.
    """
    if value is None:
        return ""

    normalized = unicodedata.normalize("NFKC", value)
    result: list[str] = []
    for character in normalized:
        if character.isdecimal():
            result.append(str(unicodedata.decimal(character)))
        elif character == "+" and not result:
            result.append(character)
        elif character.isspace() or unicodedata.category(character).startswith("P"):
            continue
        else:
            result.append(character.casefold())
    return "".join(result)


def normalize_label(value: str) -> str:
    """Normalize a profile/category/tag label for profile-scoped matching."""
    return " ".join(unicodedata.normalize("NFKC", value).split()).casefold()


def _trimmed(value: str, field_name: str, maximum: int, *, required: bool = False) -> str:
    cleaned = value.strip()
    if required and not cleaned:
        raise ContactValidationError(f"{field_name} cannot be empty.")
    if len(cleaned) > maximum:
        raise ContactValidationError(f"{field_name} exceeds {maximum} characters.")
    return cleaned


@dataclass(frozen=True, slots=True)
class ContactDraft:
    """Validated user-entered values for creating or updating a contact."""

    first_name: str = ""
    last_name: str = ""
    mobile_number: str = ""
    landline_number: str = ""
    extension: str = ""
    organization: str = ""
    department: str = ""
    job_title: str = ""
    email: str = ""
    address: str = ""
    description: str = ""
    category_id: int | None = None

    def __post_init__(self) -> None:
        values = {
            "first_name": _trimmed(self.first_name, "First name", MAX_NAME_LENGTH, required=True),
            "last_name": _trimmed(self.last_name, "Last name", MAX_NAME_LENGTH, required=True),
            "mobile_number": _trimmed(
                self.mobile_number, "Mobile number", MAX_PHONE_LENGTH, required=True
            ),
            "landline_number": _trimmed(self.landline_number, "Landline number", MAX_PHONE_LENGTH),
            "extension": _trimmed(self.extension, "Extension", MAX_EXTENSION_LENGTH),
            "organization": _trimmed(self.organization, "Organization", MAX_ORGANIZATION_LENGTH),
            "department": _trimmed(self.department, "Department", MAX_DEPARTMENT_LENGTH),
            "job_title": _trimmed(self.job_title, "Job title", MAX_JOB_TITLE_LENGTH),
            "email": _trimmed(self.email, "Email", MAX_EMAIL_LENGTH),
            "address": _trimmed(self.address, "Address", MAX_ADDRESS_LENGTH),
            "description": _trimmed(self.description, "Description", MAX_DESCRIPTION_LENGTH),
        }
        email = values["email"]
        if email and (
            email.count("@") != 1
            or any(character.isspace() for character in email)
            or not all(email.split("@", maxsplit=1))
        ):
            raise ContactValidationError("Email must contain one non-empty local and domain part.")
        if self.category_id is not None and self.category_id <= 0:
            raise ContactValidationError("Category id must be positive.")
        for field_name, value in values.items():
            object.__setattr__(self, field_name, value)

    @property
    def full_name(self) -> str:
        """Return the display name derived from available name components."""
        return " ".join(part for part in (self.first_name, self.last_name) if part)

    @property
    def mobile_normalized(self) -> str:
        """Return a phone comparison value while preserving ``mobile_number``."""
        return normalize_phone(self.mobile_number)

    @property
    def landline_normalized(self) -> str:
        """Return a phone comparison value while preserving ``landline_number``."""
        return normalize_phone(self.landline_number)

    @property
    def email_normalized(self) -> str:
        """Return a case-folded email comparison value or an empty string."""
        return self.email.casefold()

    @property
    def organization_normalized(self) -> str:
        """Return a normalized organization value for duplicate matching."""
        return normalize_label(self.organization)

    @property
    def name_normalized(self) -> str:
        """Return a normalized full-name value for duplicate matching."""
        return normalize_label(self.full_name)


@dataclass(frozen=True, slots=True)
class CustomFieldDraft:
    """Validated definition and value for one contact-specific field."""

    field_key: str
    label: str
    value: str = ""
    value_kind: str = "text"

    def __post_init__(self) -> None:
        key = _trimmed(self.field_key, "Custom field key", 80, required=True)
        label = _trimmed(self.label, "Custom field label", 100, required=True)
        value = _trimmed(self.value, "Custom field value", MAX_CUSTOM_FIELD_VALUE_LENGTH)
        value_kind = self.value_kind.strip().casefold()
        if value_kind not in CUSTOM_FIELD_KINDS:
            raise ContactValidationError("Unsupported custom field value kind.")
        object.__setattr__(self, "field_key", key)
        object.__setattr__(self, "label", label)
        object.__setattr__(self, "value", value)
        object.__setattr__(self, "value_kind", value_kind)

    @property
    def normalized_key(self) -> str:
        """Return a stable key used for per-contact uniqueness."""
        return normalize_label(self.field_key)
