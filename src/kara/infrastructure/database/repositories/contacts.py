"""Profile-scoped contact persistence and duplicate-candidate queries."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.orm import Session

from kara.domain.contacts import (
    ContactDraft,
    ContactValidationError,
    CustomFieldDraft,
    DuplicateMatchRules,
    normalize_label,
)
from kara.infrastructure.database.models.contact import (
    Contact,
    ContactCategory,
    ContactCustomField,
    ContactTag,
    ContactTagRelation,
)
from kara.infrastructure.database.models.profile import Profile


@dataclass(frozen=True, slots=True)
class DuplicateCandidate:
    """One profile-owned contact that matches one or more duplicate signals."""

    contact_id: int
    full_name: str
    reasons: tuple[str, ...]


def _utc_now_seconds() -> int:
    return int(datetime.now(UTC).timestamp())


def _validate_color(color: str | None) -> str | None:
    if color is None or not color.strip():
        return None
    value = color.strip()
    if re.fullmatch(r"#[0-9A-Fa-f]{6}", value) is None:
        raise ValueError("Color must use the #RRGGBB format.")
    return value.upper()


class ContactRepository:
    """Database operations that always require a profile id and a caller transaction."""

    _SORT_COLUMNS = {
        "name": (Contact.last_name, Contact.first_name, Contact.id),
        "organization": (Contact.organization_normalized, Contact.id),
        "created": (Contact.created_at_utc, Contact.id),
        "updated": (Contact.updated_at_utc, Contact.id),
    }

    @staticmethod
    def _require_active_profile(session: Session, profile_id: str) -> None:
        if (
            not profile_id
            or session.scalar(
                select(Profile.id).where(Profile.id == profile_id, Profile.is_active.is_(True))
            )
            is None
        ):
            raise LookupError("The requested active profile does not exist.")

    @staticmethod
    def _require_category(session: Session, profile_id: str, category_id: int | None) -> None:
        if category_id is None:
            return
        category_exists = session.scalar(
            select(ContactCategory.id).where(
                ContactCategory.id == category_id,
                ContactCategory.profile_id == profile_id,
            )
        )
        if category_exists is None:
            raise ValueError("The selected category does not belong to this profile.")

    @staticmethod
    def _draft_values(draft: ContactDraft) -> dict[str, object]:
        return {
            "first_name": draft.first_name,
            "last_name": draft.last_name,
            "name_normalized": draft.name_normalized,
            "organization_normalized": draft.organization_normalized,
            "mobile_number": draft.mobile_number,
            "mobile_normalized": draft.mobile_normalized,
            "landline_number": draft.landline_number,
            "landline_normalized": draft.landline_normalized,
            "extension": draft.extension,
            "organization": draft.organization,
            "department": draft.department,
            "job_title": draft.job_title,
            "email": draft.email,
            "email_normalized": draft.email_normalized,
            "address": draft.address,
            "description": draft.description,
            "category_id": draft.category_id,
        }

    def create(self, session: Session, profile_id: str, draft: ContactDraft) -> Contact:
        """Add and flush a contact; the caller owns commit/rollback."""
        self._require_active_profile(session, profile_id)
        self._require_category(session, profile_id, draft.category_id)
        now = _utc_now_seconds()
        contact = Contact(
            profile_id=profile_id,
            created_at_utc=now,
            updated_at_utc=now,
            **self._draft_values(draft),
        )
        session.add(contact)
        session.flush()
        return contact

    def update(
        self,
        session: Session,
        profile_id: str,
        contact_id: int,
        draft: ContactDraft,
    ) -> Contact | None:
        """Update one active contact inside its owning profile."""
        self._require_active_profile(session, profile_id)
        self._require_category(session, profile_id, draft.category_id)
        contact = session.scalar(
            select(Contact).where(
                Contact.id == contact_id,
                Contact.profile_id == profile_id,
                Contact.deleted_at_utc.is_(None),
            )
        )
        if contact is None:
            return None
        for key, value in self._draft_values(draft).items():
            setattr(contact, key, value)
        contact.updated_at_utc = max(_utc_now_seconds(), contact.updated_at_utc + 1)
        session.flush()
        return contact

    def get(
        self,
        session: Session,
        profile_id: str,
        contact_id: int,
        *,
        include_deleted: bool = False,
    ) -> Contact | None:
        """Read a contact by id only within its explicit profile scope."""
        self._require_active_profile(session, profile_id)
        statement = select(Contact).where(
            Contact.id == contact_id,
            Contact.profile_id == profile_id,
        )
        if not include_deleted:
            statement = statement.where(Contact.deleted_at_utc.is_(None))
        return session.scalar(statement)

    def list_contacts(
        self,
        session: Session,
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
        """Return a bounded page of active contacts for one profile."""
        self._require_active_profile(session, profile_id)
        if offset < 0 or not 1 <= limit <= 200:
            raise ValueError("Pagination requires offset >= 0 and limit between 1 and 200.")
        sort_columns = self._SORT_COLUMNS.get(sort_by)
        if sort_columns is None:
            raise ValueError("Unsupported contact sort field.")

        statement = select(Contact).where(
            Contact.profile_id == profile_id,
            Contact.deleted_at_utc.is_(None),
        )
        if category_id is not None:
            statement = statement.where(Contact.category_id == category_id)
        if favorites_only:
            statement = statement.where(Contact.is_favorite.is_(True))
        search = query.strip()
        if search:
            statement = statement.where(
                or_(
                    Contact.first_name.contains(search, autoescape=True),
                    Contact.last_name.contains(search, autoescape=True),
                    Contact.organization.contains(search, autoescape=True),
                    Contact.department.contains(search, autoescape=True),
                    Contact.job_title.contains(search, autoescape=True),
                    Contact.email.contains(search, autoescape=True),
                    Contact.mobile_number.contains(search, autoescape=True),
                    Contact.landline_number.contains(search, autoescape=True),
                    Contact.address.contains(search, autoescape=True),
                    Contact.description.contains(search, autoescape=True),
                )
            )
        ordering = [column.desc() if descending else column.asc() for column in sort_columns]
        return list(session.scalars(statement.order_by(*ordering).offset(offset).limit(limit)))

    def count(
        self,
        session: Session,
        profile_id: str,
        *,
        favorites_only: bool = False,
    ) -> int:
        """Count active contacts without loading contact rows."""
        self._require_active_profile(session, profile_id)
        statement = (
            select(func.count())
            .select_from(Contact)
            .where(
                Contact.profile_id == profile_id,
                Contact.deleted_at_utc.is_(None),
            )
        )
        if favorites_only:
            statement = statement.where(Contact.is_favorite.is_(True))
        return int(session.scalar(statement) or 0)

    def recent(
        self,
        session: Session,
        profile_id: str,
        *,
        limit: int = 20,
    ) -> list[Contact]:
        """Return recently viewed active contacts within one profile."""
        self._require_active_profile(session, profile_id)
        if not 1 <= limit <= 100:
            raise ValueError("Recent contact limit must be between 1 and 100.")
        return list(
            session.scalars(
                select(Contact)
                .where(
                    Contact.profile_id == profile_id,
                    Contact.deleted_at_utc.is_(None),
                    Contact.last_viewed_at_utc.is_not(None),
                )
                .order_by(Contact.last_viewed_at_utc.desc(), Contact.id)
                .limit(limit)
            )
        )

    def set_favorite(
        self,
        session: Session,
        profile_id: str,
        contact_id: int,
        is_favorite: bool,
    ) -> bool:
        """Set favorite status and return whether an active row was updated."""
        self._require_active_profile(session, profile_id)
        result = session.execute(
            update(Contact)
            .where(
                Contact.id == contact_id,
                Contact.profile_id == profile_id,
                Contact.deleted_at_utc.is_(None),
            )
            .values(is_favorite=is_favorite, updated_at_utc=_utc_now_seconds())
        )
        return result.rowcount == 1

    def soft_delete_many(
        self,
        session: Session,
        profile_id: str,
        contact_ids: Iterable[int],
    ) -> int:
        """Move selected active contacts to trash in one profile-scoped update."""
        self._require_active_profile(session, profile_id)
        ids = tuple(dict.fromkeys(contact_ids))
        if not ids:
            return 0
        now = _utc_now_seconds()
        result = session.execute(
            update(Contact)
            .where(
                Contact.profile_id == profile_id,
                Contact.id.in_(ids),
                Contact.deleted_at_utc.is_(None),
            )
            .values(deleted_at_utc=now, updated_at_utc=now)
        )
        return int(result.rowcount or 0)

    def restore(self, session: Session, profile_id: str, contact_id: int) -> bool:
        """Restore a trashed contact only inside its owning profile."""
        self._require_active_profile(session, profile_id)
        now = _utc_now_seconds()
        result = session.execute(
            update(Contact)
            .where(
                Contact.id == contact_id,
                Contact.profile_id == profile_id,
                Contact.deleted_at_utc.is_not(None),
            )
            .values(deleted_at_utc=None, updated_at_utc=now)
        )
        return result.rowcount == 1

    def record_view(self, session: Session, profile_id: str, contact_id: int) -> bool:
        """Update recent-view metadata without changing the contact modification time."""
        self._require_active_profile(session, profile_id)
        result = session.execute(
            update(Contact)
            .where(
                Contact.id == contact_id,
                Contact.profile_id == profile_id,
                Contact.deleted_at_utc.is_(None),
            )
            .values(last_viewed_at_utc=_utc_now_seconds())
        )
        return result.rowcount == 1

    def find_duplicate_candidates(
        self,
        session: Session,
        profile_id: str,
        draft: ContactDraft,
        *,
        exclude_contact_id: int | None = None,
        limit: int = 25,
        rules: DuplicateMatchRules | None = None,
    ) -> list[DuplicateCandidate]:
        """Return evidence for possible duplicates without merging or updating rows."""
        self._require_active_profile(session, profile_id)
        rules = rules if rules is not None else DuplicateMatchRules()
        if not 1 <= limit <= 100:
            raise ValueError("Duplicate candidate limit must be between 1 and 100.")

        predicates = []
        phone_values = {
            value for value in (draft.mobile_normalized, draft.landline_normalized) if value
        }
        if rules.match_phone and phone_values:
            predicates.append(
                or_(
                    Contact.mobile_normalized.in_(phone_values),
                    Contact.landline_normalized.in_(phone_values),
                )
            )
        if rules.match_email and draft.email_normalized:
            predicates.append(Contact.email_normalized == draft.email_normalized)
        if (
            rules.match_name_and_organization
            and draft.name_normalized
            and draft.organization_normalized
        ):
            predicates.append(
                and_(
                    Contact.name_normalized == draft.name_normalized,
                    Contact.organization_normalized == draft.organization_normalized,
                )
            )
        if not predicates:
            return []

        statement = select(Contact).where(
            Contact.profile_id == profile_id,
            Contact.deleted_at_utc.is_(None),
            or_(*predicates),
        )
        if exclude_contact_id is not None:
            statement = statement.where(Contact.id != exclude_contact_id)
        contacts = session.scalars(
            statement.order_by(Contact.updated_at_utc.desc(), Contact.id).limit(limit)
        )
        candidates: list[DuplicateCandidate] = []
        for contact in contacts:
            reasons: list[str] = []
            if rules.match_phone and phone_values.intersection(
                {contact.mobile_normalized, contact.landline_normalized}
            ):
                reasons.append("phone")
            if (
                rules.match_email
                and draft.email_normalized
                and contact.email_normalized == draft.email_normalized
            ):
                reasons.append("email")
            if (
                rules.match_name_and_organization
                and draft.name_normalized
                and draft.organization_normalized
                and contact.name_normalized == draft.name_normalized
                and contact.organization_normalized == draft.organization_normalized
            ):
                reasons.append("name_organization")
            candidates.append(
                DuplicateCandidate(
                    contact_id=contact.id,
                    full_name=contact.full_name,
                    reasons=tuple(reasons),
                )
            )
        return candidates

    def create_category(
        self,
        session: Session,
        profile_id: str,
        name: str,
        color: str | None = None,
    ) -> ContactCategory:
        """Create a category with a profile-unique normalized name."""
        self._require_active_profile(session, profile_id)
        cleaned = name.strip()
        normalized = normalize_label(cleaned)
        if not cleaned or len(cleaned) > 100:
            raise ValueError("Category name must contain 1 to 100 characters.")
        now = _utc_now_seconds()
        category = ContactCategory(
            profile_id=profile_id,
            name=cleaned,
            normalized_name=normalized,
            color=_validate_color(color),
            created_at_utc=now,
            updated_at_utc=now,
        )
        session.add(category)
        session.flush()
        return category

    def list_categories(self, session: Session, profile_id: str) -> list[ContactCategory]:
        """List category labels scoped to one profile."""
        self._require_active_profile(session, profile_id)
        return list(
            session.scalars(
                select(ContactCategory)
                .where(ContactCategory.profile_id == profile_id)
                .order_by(ContactCategory.normalized_name, ContactCategory.id)
            )
        )

    def update_category(
        self,
        session: Session,
        profile_id: str,
        category_id: int,
        name: str,
        color: str | None = None,
    ) -> ContactCategory | None:
        """Update a category only in its owning profile."""
        self._require_active_profile(session, profile_id)
        category = session.scalar(
            select(ContactCategory).where(
                ContactCategory.profile_id == profile_id,
                ContactCategory.id == category_id,
            )
        )
        if category is None:
            return None
        cleaned = name.strip()
        if not cleaned or len(cleaned) > 100:
            raise ValueError("Category name must contain 1 to 100 characters.")
        category.name = cleaned
        category.normalized_name = normalize_label(cleaned)
        category.color = _validate_color(color)
        category.updated_at_utc = max(_utc_now_seconds(), category.updated_at_utc + 1)
        session.flush()
        return category

    def delete_category(self, session: Session, profile_id: str, category_id: int) -> bool:
        """Delete an unused category; callers must reassign contacts first."""
        self._require_active_profile(session, profile_id)
        category = session.scalar(
            select(ContactCategory).where(
                ContactCategory.profile_id == profile_id,
                ContactCategory.id == category_id,
            )
        )
        if category is None:
            return False
        assigned = session.scalar(
            select(Contact.id)
            .where(
                Contact.profile_id == profile_id,
                Contact.category_id == category_id,
            )
            .limit(1)
        )
        if assigned is not None:
            raise ValueError("Reassign contacts before deleting this category.")
        session.delete(category)
        session.flush()
        return True

    def create_tag(
        self,
        session: Session,
        profile_id: str,
        name: str,
        color: str | None = None,
    ) -> ContactTag:
        """Create a profile-unique tag."""
        self._require_active_profile(session, profile_id)
        cleaned = name.strip()
        normalized = normalize_label(cleaned)
        if not cleaned or len(cleaned) > 100:
            raise ValueError("Tag name must contain 1 to 100 characters.")
        tag = ContactTag(
            profile_id=profile_id,
            name=cleaned,
            normalized_name=normalized,
            color=_validate_color(color),
            created_at_utc=_utc_now_seconds(),
        )
        session.add(tag)
        session.flush()
        return tag

    def list_tags(self, session: Session, profile_id: str) -> list[ContactTag]:
        """List tags scoped to one profile."""
        self._require_active_profile(session, profile_id)
        return list(
            session.scalars(
                select(ContactTag)
                .where(ContactTag.profile_id == profile_id)
                .order_by(ContactTag.normalized_name, ContactTag.id)
            )
        )

    def delete_tag(self, session: Session, profile_id: str, tag_id: int) -> bool:
        """Delete one profile-owned tag and its relation rows."""
        self._require_active_profile(session, profile_id)
        tag = session.scalar(
            select(ContactTag).where(
                ContactTag.profile_id == profile_id,
                ContactTag.id == tag_id,
            )
        )
        if tag is None:
            return False
        session.delete(tag)
        session.flush()
        return True

    def set_contact_tags(
        self,
        session: Session,
        profile_id: str,
        contact_id: int,
        names: Iterable[str],
    ) -> list[ContactTag]:
        """Replace tag links, creating missing profile tags within this transaction."""
        self._require_active_profile(session, profile_id)
        contact = self.get(session, profile_id, contact_id)
        if contact is None:
            raise LookupError("The active contact does not exist in this profile.")
        normalized_names: dict[str, str] = {}
        for name in names:
            cleaned = name.strip()
            normalized = normalize_label(cleaned)
            if not cleaned or len(cleaned) > 100:
                raise ValueError("Tag names must contain 1 to 100 characters.")
            normalized_names.setdefault(normalized, cleaned)
        if len(normalized_names) > 50:
            raise ValueError("A contact can have at most 50 tags.")

        tags: list[ContactTag] = []
        for normalized, name in normalized_names.items():
            tag = session.scalar(
                select(ContactTag).where(
                    ContactTag.profile_id == profile_id,
                    ContactTag.normalized_name == normalized,
                )
            )
            if tag is None:
                tag = ContactTag(
                    profile_id=profile_id,
                    name=name,
                    normalized_name=normalized,
                    created_at_utc=_utc_now_seconds(),
                )
                session.add(tag)
                session.flush()
            tags.append(tag)

        session.execute(
            delete(ContactTagRelation).where(
                ContactTagRelation.profile_id == profile_id,
                ContactTagRelation.contact_id == contact_id,
            )
        )
        session.add_all(
            ContactTagRelation(profile_id=profile_id, contact_id=contact_id, tag_id=tag.id)
            for tag in tags
        )
        session.flush()
        return sorted(tags, key=lambda tag: (tag.normalized_name, tag.id))

    def list_contact_tags(
        self, session: Session, profile_id: str, contact_id: int
    ) -> list[ContactTag]:
        """List tags for one active contact in the supplied profile."""
        self._require_active_profile(session, profile_id)
        statement = (
            select(ContactTag)
            .join(
                ContactTagRelation,
                and_(
                    ContactTagRelation.profile_id == ContactTag.profile_id,
                    ContactTagRelation.tag_id == ContactTag.id,
                ),
            )
            .where(
                ContactTagRelation.profile_id == profile_id,
                ContactTagRelation.contact_id == contact_id,
            )
            .order_by(ContactTag.normalized_name, ContactTag.id)
        )
        return list(session.scalars(statement))

    def list_tag_names_for_contacts(
        self,
        session: Session,
        profile_id: str,
        contact_ids: Iterable[int],
    ) -> dict[int, tuple[str, ...]]:
        """Fetch sorted tag names for a bounded set of active profile contacts."""
        self._require_active_profile(session, profile_id)
        ids = tuple(dict.fromkeys(contact_ids))
        if len(ids) > 200:
            raise ValueError("Tag export batches cannot exceed 200 contacts.")
        if not ids:
            return {}
        statement = (
            select(ContactTagRelation.contact_id, ContactTag.name)
            .join(
                ContactTag,
                and_(
                    ContactTag.profile_id == ContactTagRelation.profile_id,
                    ContactTag.id == ContactTagRelation.tag_id,
                ),
            )
            .where(
                ContactTagRelation.profile_id == profile_id,
                ContactTagRelation.contact_id.in_(ids),
            )
            .order_by(ContactTagRelation.contact_id, ContactTag.normalized_name, ContactTag.id)
        )
        grouped: dict[int, list[str]] = {contact_id: [] for contact_id in ids}
        for contact_id, name in session.execute(statement):
            grouped[contact_id].append(name)
        return {contact_id: tuple(names) for contact_id, names in grouped.items()}

    def list_selected_contacts(
        self,
        session: Session,
        profile_id: str,
        contact_ids: Iterable[int],
    ) -> list[Contact]:
        """Return explicitly selected active contacts from one profile, in stable order."""
        self._require_active_profile(session, profile_id)
        ids = tuple(dict.fromkeys(contact_ids))
        if len(ids) > 5_000:
            raise ValueError("At most 5,000 selected contacts can be exported at once.")
        if not ids:
            return []
        statement = select(Contact).where(
            Contact.profile_id == profile_id,
            Contact.deleted_at_utc.is_(None),
            Contact.id.in_(ids),
        )
        return list(
            session.scalars(statement.order_by(Contact.last_name, Contact.first_name, Contact.id))
        )

    def replace_custom_fields(
        self,
        session: Session,
        profile_id: str,
        contact_id: int,
        fields: Iterable[CustomFieldDraft],
    ) -> list[ContactCustomField]:
        """Replace a contact's custom fields atomically within the caller's transaction."""
        self._require_active_profile(session, profile_id)
        if self.get(session, profile_id, contact_id) is None:
            raise LookupError("The active contact does not exist in this profile.")
        field_values = tuple(fields)
        if len(field_values) > 50:
            raise ValueError("A contact can have at most 50 custom fields.")
        normalized_keys = [field.normalized_key for field in field_values]
        if len(normalized_keys) != len(set(normalized_keys)):
            raise ContactValidationError("Custom field keys must be unique per contact.")

        session.execute(
            delete(ContactCustomField).where(
                ContactCustomField.profile_id == profile_id,
                ContactCustomField.contact_id == contact_id,
            )
        )
        stored_fields = [
            ContactCustomField(
                profile_id=profile_id,
                contact_id=contact_id,
                field_key=field.field_key,
                normalized_key=field.normalized_key,
                label=field.label,
                value=field.value,
                value_kind=field.value_kind,
                created_at_utc=_utc_now_seconds(),
                updated_at_utc=_utc_now_seconds(),
            )
            for field in field_values
        ]
        session.add_all(stored_fields)
        session.flush()
        return stored_fields

    def list_custom_fields(
        self, session: Session, profile_id: str, contact_id: int
    ) -> list[ContactCustomField]:
        """List custom field values for one profile-owned contact."""
        self._require_active_profile(session, profile_id)
        return list(
            session.scalars(
                select(ContactCustomField)
                .where(
                    ContactCustomField.profile_id == profile_id,
                    ContactCustomField.contact_id == contact_id,
                )
                .order_by(ContactCustomField.normalized_key, ContactCustomField.id)
            )
        )
