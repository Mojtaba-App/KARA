"""Profile-scoped note persistence, templates, and interrupted-save recovery."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.orm import Session

from kara.domain.contacts import normalize_label
from kara.domain.notes import (
    BUILTIN_TEMPLATES,
    NOTE_SORT_FIELDS,
    NOTE_VIEWS,
    NoteDraft,
    NoteTemplateDraft,
    NoteValidationError,
    normalize_tags,
    sanitize_note_html,
    validate_color,
)
from kara.infrastructure.database.models.note import (
    Note,
    NoteCategory,
    NoteRecovery,
    NoteTag,
    NoteTagRelation,
    NoteTemplate,
)
from kara.infrastructure.database.models.profile import Profile


@dataclass(frozen=True, slots=True)
class NoteRecoverySnapshot:
    """Unsaved editor state captured for one profile."""

    profile_id: str
    note_id: int | None
    title: str
    body_html: str
    category_id: int | None
    color: str | None
    tags: tuple[str, ...]
    is_favorite: bool
    is_pinned: bool
    is_archived: bool
    updated_at_utc: int


def _utc_now_seconds() -> int:
    return int(datetime.now(UTC).timestamp())


class NoteRepository:
    """Database operations that always require a profile id and a caller transaction."""

    _SORT_COLUMNS = {
        "title": (Note.title_normalized, Note.id),
        "created": (Note.created_at_utc, Note.id),
        "updated": (Note.updated_at_utc, Note.id),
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
            select(NoteCategory.id).where(
                NoteCategory.id == category_id,
                NoteCategory.profile_id == profile_id,
            )
        )
        if category_exists is None:
            raise ValueError("The selected category does not belong to this profile.")

    @staticmethod
    def _draft_values(draft: NoteDraft) -> dict[str, object]:
        return {
            "title": draft.title,
            "title_normalized": draft.title_normalized,
            "body_html": draft.body_html,
            "body_plain": draft.body_plain,
            "category_id": draft.category_id,
            "color": draft.color,
            "is_favorite": draft.is_favorite,
            "is_pinned": draft.is_pinned,
            "is_archived": draft.is_archived,
        }

    def create(self, session: Session, profile_id: str, draft: NoteDraft) -> Note:
        """Add and flush a note; the caller owns commit/rollback."""
        self._require_active_profile(session, profile_id)
        self._require_category(session, profile_id, draft.category_id)
        now = _utc_now_seconds()
        note = Note(
            profile_id=profile_id,
            created_at_utc=now,
            updated_at_utc=now,
            **self._draft_values(draft),
        )
        session.add(note)
        session.flush()
        return note

    def update(
        self,
        session: Session,
        profile_id: str,
        note_id: int,
        draft: NoteDraft,
        *,
        include_deleted: bool = False,
    ) -> Note | None:
        """Update one note inside its owning profile."""
        self._require_active_profile(session, profile_id)
        self._require_category(session, profile_id, draft.category_id)
        note = self.get(session, profile_id, note_id, include_deleted=include_deleted)
        if note is None:
            return None
        for key, value in self._draft_values(draft).items():
            setattr(note, key, value)
        note.updated_at_utc = max(_utc_now_seconds(), note.updated_at_utc + 1)
        session.flush()
        return note

    def get(
        self,
        session: Session,
        profile_id: str,
        note_id: int,
        *,
        include_deleted: bool = False,
    ) -> Note | None:
        """Read a note by id only within its explicit profile scope."""
        self._require_active_profile(session, profile_id)
        statement = select(Note).where(Note.id == note_id, Note.profile_id == profile_id)
        if not include_deleted:
            statement = statement.where(Note.deleted_at_utc.is_(None))
        return session.scalar(statement)

    def list_notes(
        self,
        session: Session,
        profile_id: str,
        *,
        query: str = "",
        category_id: int | None = None,
        favorites_only: bool = False,
        pinned_only: bool = False,
        view: str = "active",
        sort_by: str = "updated",
        descending: bool = True,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Note]:
        """Return a bounded page of profile-owned notes for one view."""
        self._require_active_profile(session, profile_id)
        if offset < 0 or not 1 <= limit <= 200:
            raise ValueError("Pagination requires offset >= 0 and limit between 1 and 200.")
        if view not in NOTE_VIEWS:
            raise ValueError("Unsupported note view.")
        if sort_by not in NOTE_SORT_FIELDS:
            raise ValueError("Unsupported note sort field.")
        sort_columns = self._SORT_COLUMNS[sort_by]

        statement = select(Note).where(Note.profile_id == profile_id)
        if view == "trash":
            statement = statement.where(Note.deleted_at_utc.is_not(None))
        else:
            statement = statement.where(Note.deleted_at_utc.is_(None))
            statement = statement.where(Note.is_archived.is_(view == "archived"))
        if category_id is not None:
            statement = statement.where(Note.category_id == category_id)
        if favorites_only:
            statement = statement.where(Note.is_favorite.is_(True))
        if pinned_only:
            statement = statement.where(Note.is_pinned.is_(True))
        search = query.strip()
        if search:
            statement = statement.where(
                or_(
                    Note.title.contains(search, autoescape=True),
                    Note.body_plain.contains(search, autoescape=True),
                )
            )
        sort_ordering = [column.desc() if descending else column.asc() for column in sort_columns]
        return list(
            session.scalars(
                statement.order_by(Note.is_pinned.desc(), *sort_ordering)
                .offset(offset)
                .limit(limit)
            )
        )

    def count(
        self,
        session: Session,
        profile_id: str,
        *,
        view: str = "active",
        favorites_only: bool = False,
    ) -> int:
        """Count profile-owned notes in one view without loading rows."""
        self._require_active_profile(session, profile_id)
        if view not in NOTE_VIEWS:
            raise ValueError("Unsupported note view.")
        statement = select(func.count()).select_from(Note).where(Note.profile_id == profile_id)
        if view == "trash":
            statement = statement.where(Note.deleted_at_utc.is_not(None))
        else:
            statement = statement.where(
                Note.deleted_at_utc.is_(None),
                Note.is_archived.is_(view == "archived"),
            )
        if favorites_only:
            statement = statement.where(Note.is_favorite.is_(True))
        return int(session.scalar(statement) or 0)

    def set_flag(
        self,
        session: Session,
        profile_id: str,
        note_id: int,
        field_name: str,
        value: bool,
    ) -> bool:
        """Set favorite, pin, or archive on one active note."""
        if field_name not in {"is_favorite", "is_pinned", "is_archived"}:
            raise ValueError("Unsupported note flag.")
        self._require_active_profile(session, profile_id)
        note = self.get(session, profile_id, note_id)
        if note is None:
            return False
        setattr(note, field_name, value)
        note.updated_at_utc = max(_utc_now_seconds(), note.updated_at_utc + 1)
        session.flush()
        return True

    def duplicate(self, session: Session, profile_id: str, note_id: int) -> Note | None:
        """Copy one active note and its tags inside the same profile."""
        source = self.get(session, profile_id, note_id)
        if source is None:
            return None
        suffix = " (رونوشت)"
        title = f"{source.title[: 200 - len(suffix)]}{suffix}"
        draft = NoteDraft(
            title=title,
            body_html=source.body_html,
            category_id=source.category_id,
            color=source.color,
            is_favorite=False,
            is_pinned=False,
            is_archived=False,
        )
        copy = self.create(session, profile_id, draft)
        tags = [tag.name for tag in self.list_note_tags(session, profile_id, source.id)]
        self.set_note_tags(session, profile_id, copy.id, tags)
        return copy

    def soft_delete_many(
        self,
        session: Session,
        profile_id: str,
        note_ids: Iterable[int],
    ) -> int:
        """Move selected active notes to trash in one profile-scoped update."""
        self._require_active_profile(session, profile_id)
        ids = tuple(dict.fromkeys(note_ids))
        if not ids:
            return 0
        now = _utc_now_seconds()
        notes = list(
            session.scalars(
                select(Note).where(
                    Note.profile_id == profile_id,
                    Note.id.in_(ids),
                    Note.deleted_at_utc.is_(None),
                )
            )
        )
        for note in notes:
            note.deleted_at_utc = now
            note.updated_at_utc = now
        session.flush()
        return len(notes)

    def restore(self, session: Session, profile_id: str, note_id: int) -> bool:
        """Restore a trashed note only inside its owning profile."""
        self._require_active_profile(session, profile_id)
        note = self.get(session, profile_id, note_id, include_deleted=True)
        if note is None or note.deleted_at_utc is None:
            return False
        note.deleted_at_utc = None
        note.updated_at_utc = _utc_now_seconds()
        session.flush()
        return True

    def permanently_delete(self, session: Session, profile_id: str, note_id: int) -> bool:
        """Permanently remove a trashed note and its tag relations."""
        self._require_active_profile(session, profile_id)
        note = self.get(session, profile_id, note_id, include_deleted=True)
        if note is None or note.deleted_at_utc is None:
            return False
        session.execute(
            delete(NoteTagRelation).where(
                NoteTagRelation.profile_id == profile_id,
                NoteTagRelation.note_id == note_id,
            )
        )
        session.delete(note)
        session.flush()
        return True

    def create_category(
        self,
        session: Session,
        profile_id: str,
        name: str,
        color: str | None = None,
    ) -> NoteCategory:
        """Create a category with a profile-unique normalized name."""
        self._require_active_profile(session, profile_id)
        cleaned = name.strip()
        if not cleaned or len(cleaned) > 100:
            raise ValueError("Category name must contain 1 to 100 characters.")
        now = _utc_now_seconds()
        category = NoteCategory(
            profile_id=profile_id,
            name=cleaned,
            normalized_name=normalize_label(cleaned),
            color=validate_color(color),
            created_at_utc=now,
            updated_at_utc=now,
        )
        session.add(category)
        session.flush()
        return category

    def list_categories(self, session: Session, profile_id: str) -> list[NoteCategory]:
        """List category labels scoped to one profile."""
        self._require_active_profile(session, profile_id)
        return list(
            session.scalars(
                select(NoteCategory)
                .where(NoteCategory.profile_id == profile_id)
                .order_by(NoteCategory.normalized_name, NoteCategory.id)
            )
        )

    def update_category(
        self,
        session: Session,
        profile_id: str,
        category_id: int,
        name: str,
        color: str | None = None,
    ) -> NoteCategory | None:
        """Update a category only in its owning profile."""
        self._require_active_profile(session, profile_id)
        category = session.scalar(
            select(NoteCategory).where(
                NoteCategory.profile_id == profile_id,
                NoteCategory.id == category_id,
            )
        )
        if category is None:
            return None
        cleaned = name.strip()
        if not cleaned or len(cleaned) > 100:
            raise ValueError("Category name must contain 1 to 100 characters.")
        category.name = cleaned
        category.normalized_name = normalize_label(cleaned)
        category.color = validate_color(color)
        category.updated_at_utc = max(_utc_now_seconds(), category.updated_at_utc + 1)
        session.flush()
        return category

    def delete_category(self, session: Session, profile_id: str, category_id: int) -> bool:
        """Delete an unused category; callers must reassign notes first."""
        self._require_active_profile(session, profile_id)
        category = session.scalar(
            select(NoteCategory).where(
                NoteCategory.profile_id == profile_id,
                NoteCategory.id == category_id,
            )
        )
        if category is None:
            return False
        assigned = session.scalar(
            select(Note.id)
            .where(Note.profile_id == profile_id, Note.category_id == category_id)
            .limit(1)
        )
        if assigned is not None:
            raise ValueError("Reassign notes before deleting this category.")
        session.delete(category)
        session.flush()
        return True

    def set_note_tags(
        self,
        session: Session,
        profile_id: str,
        note_id: int,
        names: Iterable[str],
    ) -> list[NoteTag]:
        """Replace tag links, creating missing profile tags within this transaction."""
        self._require_active_profile(session, profile_id)
        note = self.get(session, profile_id, note_id, include_deleted=True)
        if note is None:
            raise LookupError("The note does not exist in this profile.")
        cleaned_names = normalize_tags(tuple(names))
        tags: list[NoteTag] = []
        for name in cleaned_names:
            normalized = normalize_label(name)
            tag = session.scalar(
                select(NoteTag).where(
                    NoteTag.profile_id == profile_id,
                    NoteTag.normalized_name == normalized,
                )
            )
            if tag is None:
                tag = NoteTag(
                    profile_id=profile_id,
                    name=name,
                    normalized_name=normalized,
                    created_at_utc=_utc_now_seconds(),
                )
                session.add(tag)
                session.flush()
            tags.append(tag)
        session.execute(
            delete(NoteTagRelation).where(
                NoteTagRelation.profile_id == profile_id,
                NoteTagRelation.note_id == note_id,
            )
        )
        session.add_all(
            NoteTagRelation(profile_id=profile_id, note_id=note_id, tag_id=tag.id) for tag in tags
        )
        session.flush()
        return sorted(tags, key=lambda tag: (tag.normalized_name, tag.id))

    def list_note_tags(self, session: Session, profile_id: str, note_id: int) -> list[NoteTag]:
        """List tags for one note in the supplied profile."""
        self._require_active_profile(session, profile_id)
        statement = (
            select(NoteTag)
            .join(
                NoteTagRelation,
                and_(
                    NoteTagRelation.profile_id == NoteTag.profile_id,
                    NoteTagRelation.tag_id == NoteTag.id,
                ),
            )
            .where(
                NoteTagRelation.profile_id == profile_id,
                NoteTagRelation.note_id == note_id,
            )
            .order_by(NoteTag.normalized_name, NoteTag.id)
        )
        return list(session.scalars(statement))

    def list_tags(self, session: Session, profile_id: str) -> list[NoteTag]:
        """List tags scoped to one profile."""
        self._require_active_profile(session, profile_id)
        return list(
            session.scalars(
                select(NoteTag)
                .where(NoteTag.profile_id == profile_id)
                .order_by(NoteTag.normalized_name, NoteTag.id)
            )
        )

    def ensure_builtin_templates(self, session: Session) -> None:
        """Insert missing immutable built-in templates without changing user rows."""
        existing = {
            template.kind
            for template in session.scalars(
                select(NoteTemplate).where(NoteTemplate.is_builtin.is_(True))
            )
        }
        now = _utc_now_seconds()
        for draft in BUILTIN_TEMPLATES:
            if draft.kind in existing:
                continue
            session.add(
                NoteTemplate(
                    profile_id=None,
                    title=draft.title,
                    normalized_title=draft.title_normalized,
                    body_html=draft.body_html,
                    body_plain=draft.body_plain,
                    kind=draft.kind,
                    is_builtin=True,
                    created_at_utc=now,
                    updated_at_utc=now,
                )
            )
        session.flush()

    def list_templates(self, session: Session, profile_id: str) -> list[NoteTemplate]:
        """List built-in templates plus templates owned by one profile."""
        self._require_active_profile(session, profile_id)
        return list(
            session.scalars(
                select(NoteTemplate)
                .where(
                    or_(
                        NoteTemplate.is_builtin.is_(True),
                        NoteTemplate.profile_id == profile_id,
                    )
                )
                .order_by(NoteTemplate.is_builtin.desc(), NoteTemplate.normalized_title)
            )
        )

    def get_template(
        self, session: Session, profile_id: str, template_id: int
    ) -> NoteTemplate | None:
        """Return a built-in template or one owned by the requested profile."""
        self._require_active_profile(session, profile_id)
        return session.scalar(
            select(NoteTemplate).where(
                NoteTemplate.id == template_id,
                or_(
                    NoteTemplate.is_builtin.is_(True),
                    NoteTemplate.profile_id == profile_id,
                ),
            )
        )

    def create_template(
        self,
        session: Session,
        profile_id: str,
        draft: NoteTemplateDraft,
    ) -> NoteTemplate:
        """Create a profile-owned template; built-in kinds cannot be created here."""
        self._require_active_profile(session, profile_id)
        if draft.kind != "user":
            raise NoteValidationError("User templates must use the user kind.")
        now = _utc_now_seconds()
        template = NoteTemplate(
            profile_id=profile_id,
            title=draft.title,
            normalized_title=draft.title_normalized,
            body_html=draft.body_html,
            body_plain=draft.body_plain,
            kind="user",
            is_builtin=False,
            created_at_utc=now,
            updated_at_utc=now,
        )
        session.add(template)
        session.flush()
        return template

    def update_template(
        self,
        session: Session,
        profile_id: str,
        template_id: int,
        draft: NoteTemplateDraft,
    ) -> NoteTemplate | None:
        """Update a profile-owned template; built-in templates stay immutable."""
        template = self.get_template(session, profile_id, template_id)
        if template is None:
            return None
        if template.is_builtin:
            raise NoteValidationError("Built-in templates cannot be edited.")
        template.title = draft.title
        template.normalized_title = draft.title_normalized
        template.body_html = draft.body_html
        template.body_plain = draft.body_plain
        template.updated_at_utc = max(_utc_now_seconds(), template.updated_at_utc + 1)
        session.flush()
        return template

    def delete_template(self, session: Session, profile_id: str, template_id: int) -> bool:
        """Delete a profile-owned template; built-in templates cannot be removed."""
        template = self.get_template(session, profile_id, template_id)
        if template is None:
            return False
        if template.is_builtin:
            raise NoteValidationError("Built-in templates cannot be deleted.")
        session.delete(template)
        session.flush()
        return True

    def save_recovery(
        self,
        session: Session,
        profile_id: str,
        *,
        note_id: int | None,
        title: str,
        body_html: str,
        category_id: int | None,
        color: str | None,
        tags: Iterable[str],
        is_favorite: bool,
        is_pinned: bool,
        is_archived: bool,
    ) -> NoteRecovery:
        """Replace the single recovery snapshot for one profile."""
        self._require_active_profile(session, profile_id)
        snapshot = session.get(NoteRecovery, profile_id)
        payload = {
            "note_id": note_id,
            "title": title.strip()[:200],
            "body_html": sanitize_note_html(body_html),
            "category_id": category_id,
            "color": validate_color(color),
            "tags_json": json.dumps(list(normalize_tags(tuple(tags))), ensure_ascii=False),
            "is_favorite": bool(is_favorite),
            "is_pinned": bool(is_pinned),
            "is_archived": bool(is_archived),
            "updated_at_utc": _utc_now_seconds(),
        }
        if snapshot is None:
            snapshot = NoteRecovery(profile_id=profile_id, **payload)
            session.add(snapshot)
        else:
            for key, value in payload.items():
                setattr(snapshot, key, value)
        session.flush()
        return snapshot

    def get_recovery(self, session: Session, profile_id: str) -> NoteRecoverySnapshot | None:
        """Return the unsaved editor snapshot for one profile, if present."""
        self._require_active_profile(session, profile_id)
        snapshot = session.get(NoteRecovery, profile_id)
        if snapshot is None:
            return None
        try:
            raw_tags = json.loads(snapshot.tags_json)
        except json.JSONDecodeError:
            raw_tags = []
        tags = tuple(str(item) for item in raw_tags) if isinstance(raw_tags, list) else ()
        return NoteRecoverySnapshot(
            profile_id=snapshot.profile_id,
            note_id=snapshot.note_id,
            title=snapshot.title,
            body_html=snapshot.body_html,
            category_id=snapshot.category_id,
            color=snapshot.color,
            tags=tags,
            is_favorite=snapshot.is_favorite,
            is_pinned=snapshot.is_pinned,
            is_archived=snapshot.is_archived,
            updated_at_utc=snapshot.updated_at_utc,
        )

    def clear_recovery(self, session: Session, profile_id: str) -> None:
        """Remove the recovery snapshot after a successful save or discard."""
        self._require_active_profile(session, profile_id)
        snapshot = session.get(NoteRecovery, profile_id)
        if snapshot is not None:
            session.delete(snapshot)
            session.flush()
