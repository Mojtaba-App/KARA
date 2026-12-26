"""Note use cases with explicit profile scope and transaction ownership."""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy.orm import Session, sessionmaker

from kara.domain.notes import NoteDraft, NoteTemplateDraft
from kara.infrastructure.database.models.note import Note, NoteCategory, NoteTag, NoteTemplate
from kara.infrastructure.database.repositories.notes import NoteRecoverySnapshot, NoteRepository


class NoteService:
    """Commit note workflows atomically through the configured session factory."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        repository: NoteRepository | None = None,
    ) -> None:
        self._sessions = sessions
        self._repository = repository or NoteRepository()

    def create(self, profile_id: str, draft: NoteDraft) -> Note:
        """Create one note in a transaction scoped to the requested profile."""
        with self._sessions.begin() as session:
            return self._repository.create(session, profile_id, draft)

    def save_note(
        self,
        profile_id: str,
        draft: NoteDraft,
        *,
        note_id: int | None = None,
        tags: Iterable[str] = (),
    ) -> Note | None:
        """Save note fields and tags in one transaction, then clear recovery."""
        tag_values = tuple(tags)
        with self._sessions.begin() as session:
            note: Note | None
            if note_id is None:
                note = self._repository.create(session, profile_id, draft)
            else:
                note = self._repository.update(session, profile_id, note_id, draft)
                if note is None:
                    return None
            self._repository.set_note_tags(session, profile_id, note.id, tag_values)
            self._repository.clear_recovery(session, profile_id)
            return note

    def update(self, profile_id: str, note_id: int, draft: NoteDraft) -> Note | None:
        """Update a note in its owning profile or return ``None`` if absent."""
        with self._sessions.begin() as session:
            return self._repository.update(session, profile_id, note_id, draft)

    def get(self, profile_id: str, note_id: int, *, include_deleted: bool = False) -> Note | None:
        """Read a note within one explicit profile boundary."""
        with self._sessions() as session:
            return self._repository.get(
                session, profile_id, note_id, include_deleted=include_deleted
            )

    def list_notes(
        self,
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
        """Return one bounded, filtered page of profile-owned notes."""
        with self._sessions() as session:
            return self._repository.list_notes(
                session,
                profile_id,
                query=query,
                category_id=category_id,
                favorites_only=favorites_only,
                pinned_only=pinned_only,
                view=view,
                sort_by=sort_by,
                descending=descending,
                offset=offset,
                limit=limit,
            )

    def count(
        self,
        profile_id: str,
        *,
        view: str = "active",
        favorites_only: bool = False,
    ) -> int:
        """Count profile-owned notes in one view without loading rows."""
        with self._sessions() as session:
            return self._repository.count(
                session, profile_id, view=view, favorites_only=favorites_only
            )

    def set_favorite(self, profile_id: str, note_id: int, value: bool) -> bool:
        """Set favorite state in a short transaction."""
        with self._sessions.begin() as session:
            return self._repository.set_flag(session, profile_id, note_id, "is_favorite", value)

    def set_pinned(self, profile_id: str, note_id: int, value: bool) -> bool:
        """Set pin state in a short transaction."""
        with self._sessions.begin() as session:
            return self._repository.set_flag(session, profile_id, note_id, "is_pinned", value)

    def set_archived(self, profile_id: str, note_id: int, value: bool) -> bool:
        """Archive or unarchive a note in a short transaction."""
        with self._sessions.begin() as session:
            return self._repository.set_flag(session, profile_id, note_id, "is_archived", value)

    def duplicate(self, profile_id: str, note_id: int) -> Note | None:
        """Copy a note and its tags inside the owning profile."""
        with self._sessions.begin() as session:
            return self._repository.duplicate(session, profile_id, note_id)

    def soft_delete_many(self, profile_id: str, note_ids: Iterable[int]) -> int:
        """Move selected notes to trash as one transaction."""
        with self._sessions.begin() as session:
            return self._repository.soft_delete_many(session, profile_id, note_ids)

    def restore(self, profile_id: str, note_id: int) -> bool:
        """Restore a note from trash within its owner profile."""
        with self._sessions.begin() as session:
            return self._repository.restore(session, profile_id, note_id)

    def permanently_delete(self, profile_id: str, note_id: int) -> bool:
        """Permanently delete a trashed note after confirmation."""
        with self._sessions.begin() as session:
            return self._repository.permanently_delete(session, profile_id, note_id)

    def create_category(self, profile_id: str, name: str, color: str | None = None) -> NoteCategory:
        """Create a profile-owned note category."""
        with self._sessions.begin() as session:
            return self._repository.create_category(session, profile_id, name, color)

    def list_categories(self, profile_id: str) -> list[NoteCategory]:
        """List categories in one profile."""
        with self._sessions() as session:
            return self._repository.list_categories(session, profile_id)

    def update_category(
        self,
        profile_id: str,
        category_id: int,
        name: str,
        color: str | None = None,
    ) -> NoteCategory | None:
        """Update a category in its owning profile."""
        with self._sessions.begin() as session:
            return self._repository.update_category(session, profile_id, category_id, name, color)

    def delete_category(self, profile_id: str, category_id: int) -> bool:
        """Delete an unused category without detaching assigned notes."""
        with self._sessions.begin() as session:
            return self._repository.delete_category(session, profile_id, category_id)

    def list_tags(self, profile_id: str) -> list[NoteTag]:
        """List tags in one profile."""
        with self._sessions() as session:
            return self._repository.list_tags(session, profile_id)

    def list_note_tags(self, profile_id: str, note_id: int) -> list[NoteTag]:
        """List tag values for a single note."""
        with self._sessions() as session:
            return self._repository.list_note_tags(session, profile_id, note_id)

    def set_tags(self, profile_id: str, note_id: int, names: Iterable[str]) -> list[NoteTag]:
        """Replace note tags in one transaction."""
        with self._sessions.begin() as session:
            return self._repository.set_note_tags(session, profile_id, note_id, names)

    def ensure_builtin_templates(self) -> None:
        """Insert missing built-in templates after migrations."""
        with self._sessions.begin() as session:
            self._repository.ensure_builtin_templates(session)

    def list_templates(self, profile_id: str) -> list[NoteTemplate]:
        """List built-in templates plus templates owned by one profile."""
        with self._sessions() as session:
            return self._repository.list_templates(session, profile_id)

    def get_template(self, profile_id: str, template_id: int) -> NoteTemplate | None:
        """Return a built-in template or one owned by the requested profile."""
        with self._sessions() as session:
            return self._repository.get_template(session, profile_id, template_id)

    def create_template(self, profile_id: str, draft: NoteTemplateDraft) -> NoteTemplate:
        """Create a profile-owned note template."""
        with self._sessions.begin() as session:
            return self._repository.create_template(session, profile_id, draft)

    def update_template(
        self, profile_id: str, template_id: int, draft: NoteTemplateDraft
    ) -> NoteTemplate | None:
        """Update a user template in its owning profile."""
        with self._sessions.begin() as session:
            return self._repository.update_template(session, profile_id, template_id, draft)

    def delete_template(self, profile_id: str, template_id: int) -> bool:
        """Delete a user template in its owning profile."""
        with self._sessions.begin() as session:
            return self._repository.delete_template(session, profile_id, template_id)

    def save_recovery(
        self,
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
    ) -> None:
        """Persist the current unsaved editor snapshot for later recovery."""
        with self._sessions.begin() as session:
            self._repository.save_recovery(
                session,
                profile_id,
                note_id=note_id,
                title=title,
                body_html=body_html,
                category_id=category_id,
                color=color,
                tags=tags,
                is_favorite=is_favorite,
                is_pinned=is_pinned,
                is_archived=is_archived,
            )

    def get_recovery(self, profile_id: str) -> NoteRecoverySnapshot | None:
        """Return the unsaved editor snapshot for one profile, if present."""
        with self._sessions() as session:
            return self._repository.get_recovery(session, profile_id)

    def clear_recovery(self, profile_id: str) -> None:
        """Discard the recovery snapshot after restore or explicit cancel."""
        with self._sessions.begin() as session:
            self._repository.clear_recovery(session, profile_id)
