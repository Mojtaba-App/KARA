"""Contact domain validation and phone comparison normalization tests."""

import pytest

from kara.domain.contacts import (
    ContactDraft,
    ContactValidationError,
    CustomFieldDraft,
    normalize_phone,
)


def test_contact_draft_requires_first_name_last_name_and_mobile() -> None:
    with pytest.raises(ContactValidationError, match="First name cannot be empty"):
        ContactDraft(first_name="  ", last_name="احمدی", mobile_number="0912")
    with pytest.raises(ContactValidationError, match="Last name cannot be empty"):
        ContactDraft(first_name="سارا", last_name="", mobile_number="0912")
    with pytest.raises(ContactValidationError, match="Mobile number cannot be empty"):
        ContactDraft(first_name="سارا", last_name="احمدی", mobile_number="")


def test_contact_draft_trims_fields_and_derives_full_name() -> None:
    draft = ContactDraft(
        first_name="  سارا ",
        last_name=" احمدی  ",
        mobile_number="09121234567",
        organization=" شرکت نمونه ",
    )

    assert draft.first_name == "سارا"
    assert draft.last_name == "احمدی"
    assert draft.full_name == "سارا احمدی"
    assert draft.organization == "شرکت نمونه"


def test_phone_normalization_handles_persian_and_arabic_digits_without_reformatting() -> None:
    original = "+۹۸ (۰۹۱۲) ۳۴۵-۶۷۸۹"
    draft = ContactDraft(first_name="N", last_name="A", mobile_number=original)

    assert draft.mobile_number == original
    assert draft.mobile_normalized == "+9809123456789"
    assert normalize_phone("٠١٢ ٣٤٥") == "012345"


def test_phone_normalization_does_not_infer_country_or_drop_vanity_letters() -> None:
    assert normalize_phone("0207-123") == "0207123"
    assert normalize_phone("1-800-FLOWERS") == "1800flowers"


def test_email_input_is_validated_and_normalized_for_duplicate_matching() -> None:
    draft = ContactDraft(
        first_name="A",
        last_name="B",
        mobile_number="0912",
        email="  User@Example.Test ",
    )

    assert draft.email == "User@Example.Test"
    assert draft.email_normalized == "user@example.test"

    with pytest.raises(ContactValidationError, match="Email"):
        ContactDraft(first_name="A", last_name="B", mobile_number="0912", email="not an email")


def test_contact_fields_enforce_domain_length_limits() -> None:
    with pytest.raises(ContactValidationError, match="Mobile number exceeds"):
        ContactDraft(first_name="A", last_name="B", mobile_number="1" * 81)


def test_custom_field_validates_and_normalizes_its_key_and_kind() -> None:
    field = CustomFieldDraft("  Room ", " اتاق ", " ۴۲ ", "TEXT")

    assert field.field_key == "Room"
    assert field.normalized_key == "room"
    assert field.label == "اتاق"
    assert field.value == "۴۲"
    assert field.value_kind == "text"

    with pytest.raises(ContactValidationError, match="Unsupported custom field"):
        CustomFieldDraft("key", "Label", value_kind="unknown")
