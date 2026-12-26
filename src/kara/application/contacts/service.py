"""Contact use cases with explicit profile scope and transaction ownership."""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy.orm import Session, sessionmaker

from kara.domain.contacts import ContactDraft, CustomFieldDraft, DuplicateMatchRules
from kara.infrastructure.database.models.contact import (
    Contact,
    ContactCategory,
    ContactCustomField,
    ContactTag,
)
from kara.infrastructure.database.repositories.contacts import (
    ContactRepository,
    DuplicateCandidate,
)


class ContactService:
    """Commit contact workflows atomically through the configured session factory."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        repository: ContactRepository | None = None,
    ) -> None:
        self._sessions = sessions
        self._repository = repository or ContactRepository()

    def create(self, profile_id: str, draft: ContactDraft) -> Contact:
        """Create one contact in a transaction scoped to the requested profile."""
        with self._sessions.begin() as session:
            return self._repository.create(session, profile_id, draft)

    def save_contact(
        self,
        profile_id: str,
        draft: ContactDraft,
        *,
        contact_id: int | None = None,
        tags: Iterable[str] = (),
        custom_fields: Iterable[CustomFieldDraft] = (),
    ) -> Contact | None:
        """Save core fields, tags, and custom fields in one database transaction."""
        tag_values = tuple(tags)
        custom_field_values = tuple(custom_fields)
        with self._sessions.begin() as session:
            contact: Contact | None
            if contact_id is None:
                contact = self._repository.create(session, profile_id, draft)
            else:
                contact = self._repository.update(session, profile_id, contact_id, draft)
                if contact is None:
                    return None
            self._repository.set_contact_tags(session, profile_id, contact.id, tag_values)
            self._repository.replace_custom_fields(
                session,
                profile_id,
                contact.id,
                custom_field_values,
            )
            return contact

    def update(self, profile_id: str, contact_id: int, draft: ContactDraft) -> Contact | None:
        """Update a contact in its owning profile or return ``None`` if absent."""
        with self._sessions.begin() as session:
            return self._repository.update(session, profile_id, contact_id, draft)

    def get(
        self, profile_id: str, contact_id: int, *, include_deleted: bool = False
    ) -> Contact | None:
        """Read a contact within one explicit profile boundary."""
        with self._sessions() as session:
            return self._repository.get(
                session, profile_id, contact_id, include_deleted=include_deleted
            )

    def list_contacts(
        self,
        profile_id: str,
        *,
        query: str = "",
        category_id: int | None = None,
        favorites_only: bool = False,
        sort_by: str = "name",
        descending: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Contact]:
        """Return one bounded, filtered page of profile-owned contacts."""
        with self._sessions() as session:
            return self._repository.list_contacts(
                session,
                profile_id,
                query=query,
                category_id=category_id,
                favorites_only=favorites_only,
                sort_by=sort_by,
                descending=descending,
                offset=offset,
                limit=limit,
            )

    def count(self, profile_id: str, *, favorites_only: bool = False) -> int:
        """Count profile-owned active contacts without loading the result set."""
        with self._sessions() as session:
            return self._repository.count(session, profile_id, favorites_only=favorites_only)

    def recent_contacts(self, profile_id: str, *, limit: int = 20) -> list[Contact]:
        """Return recently viewed profile-owned contacts."""
        with self._sessions() as session:
            return self._repository.recent(session, profile_id, limit=limit)

    def set_favorite(self, profile_id: str, contact_id: int, value: bool) -> bool:
        """Set favorite state in a short transaction."""
        with self._sessions.begin() as session:
            return self._repository.set_favorite(session, profile_id, contact_id, value)

    def soft_delete_many(self, profile_id: str, contact_ids: Iterable[int]) -> int:
        """Move selected contacts to trash as one transaction."""
        with self._sessions.begin() as session:
            return self._repository.soft_delete_many(session, profile_id, contact_ids)

    def restore(self, profile_id: str, contact_id: int) -> bool:
        """Restore a contact from trash within its owner profile."""
        with self._sessions.begin() as session:
            return self._repository.restore(session, profile_id, contact_id)

    def record_view(self, profile_id: str, contact_id: int) -> bool:
        """Store recent-view metadata without changing contact content timestamps."""
        with self._sessions.begin() as session:
            return self._repository.record_view(session, profile_id, contact_id)

    def find_duplicate_candidates(
        self,
        profile_id: str,
        draft: ContactDraft,
        *,
        exclude_contact_id: int | None = None,
        rules: DuplicateMatchRules | None = None,
    ) -> list[DuplicateCandidate]:
        """Return potential duplicate evidence; never merges or updates automatically."""
        with self._sessions() as session:
            return self._repository.find_duplicate_candidates(
                session,
                profile_id,
                draft,
                exclude_contact_id=exclude_contact_id,
                rules=rules,
            )

    def create_category(
        self,
        profile_id: str,
        name: str,
        color: str | None = None,
    ) -> ContactCategory:
        """Create a profile-owned contact category."""
        with self._sessions.begin() as session:
            return self._repository.create_category(session, profile_id, name, color)

    def list_categories(self, profile_id: str) -> list[ContactCategory]:
        """List categories in one profile."""
        with self._sessions() as session:
            return self._repository.list_categories(session, profile_id)

    def update_category(
        self,
        profile_id: str,
        category_id: int,
        name: str,
        color: str | None = None,
    ) -> ContactCategory | None:
        """Update a category in its owning profile."""
        with self._sessions.begin() as session:
            return self._repository.update_category(session, profile_id, category_id, name, color)

    def delete_category(self, profile_id: str, category_id: int) -> bool:
        """Delete an unused category without detaching assigned contacts."""
        with self._sessions.begin() as session:
            return self._repository.delete_category(session, profile_id, category_id)

    def create_tag(
        self,
        profile_id: str,
        name: str,
        color: str | None = None,
    ) -> ContactTag:
        """Create a profile-owned contact tag."""
        with self._sessions.begin() as session:
            return self._repository.create_tag(session, profile_id, name, color)

    def list_tags(self, profile_id: str) -> list[ContactTag]:
        """List tags in one profile."""
        with self._sessions() as session:
            return self._repository.list_tags(session, profile_id)

    def delete_tag(self, profile_id: str, tag_id: int) -> bool:
        """Delete a tag and its profile-scoped relation rows."""
        with self._sessions.begin() as session:
            return self._repository.delete_tag(session, profile_id, tag_id)

    def list_contact_tags(self, profile_id: str, contact_id: int) -> list[ContactTag]:
        """List tag values for a single contact."""
        with self._sessions() as session:
            return self._repository.list_contact_tags(session, profile_id, contact_id)

    def set_tags(self, profile_id: str, contact_id: int, names: Iterable[str]) -> list[ContactTag]:
        """Replace contact tags in one transaction."""
        with self._sessions.begin() as session:
            return self._repository.set_contact_tags(session, profile_id, contact_id, names)

    def list_custom_fields(self, profile_id: str, contact_id: int) -> list[ContactCustomField]:
        """List custom field values belonging to a contact and profile."""
        with self._sessions() as session:
            return self._repository.list_custom_fields(session, profile_id, contact_id)

    def set_custom_fields(
        self,
        profile_id: str,
        contact_id: int,
        fields: Iterable[CustomFieldDraft],
    ) -> list[ContactCustomField]:
        """Replace one contact's custom fields in a transaction."""
        with self._sessions.begin() as session:
            return self._repository.replace_custom_fields(session, profile_id, contact_id, fields)
