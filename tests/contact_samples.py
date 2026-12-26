"""Shared contact drafts for tests that need the required identity fields."""

from kara.domain.contacts import ContactDraft


def sample_contact(**overrides: object) -> ContactDraft:
    """Return a valid contact draft, applying any field overrides."""
    payload: dict[str, object] = {
        "first_name": "نام",
        "last_name": "خانوادگی",
        "mobile_number": "09120000000",
    }
    payload.update(overrides)
    return ContactDraft(**payload)  # type: ignore[arg-type]
