"""Profile-scoped note workflows, templates, recovery, and isolation tests."""

from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import Engine, inspect, select
from sqlalchemy.exc import IntegrityError

from kara.application.notes.service import NoteService
from kara.domain.notes import NoteDraft, NoteTemplateDraft, NoteValidationError
from kara.infrastructure.database.engine import (
    create_database_engine,
    create_session_factory,
)
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.models.note import Note, NoteCategory, NoteTag, NoteTagRelation
from kara.infrastructure.database.models.profile import Profile
from kara.infrastructure.database.repositories.profiles import ProfileRepository


def _service_for(tmp_path: Path) -> tuple[Engine, NoteService, str, str]:
    engine = create_database_engine(tmp_path / "notes.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    other_id = str(uuid4())
    with sessions.begin() as session:
        default_profile = ProfileRepository.ensure_default_profile(session)
        session.add(Profile(id=other_id, name="Separate", normalized_name="separate"))
    service = NoteService(sessions)
    service.ensure_builtin_templates()
    return engine, service, default_profile.id, other_id


def test_note_crud_flags_trash_duplicate_and_profile_scope(tmp_path: Path) -> None:
    engine, service, owner_id, other_id = _service_for(tmp_path)
    try:
        created = service.save_note(
            owner_id,
            NoteDraft(title="جلسه", body_html="<p>متن فارسی</p>", color="#2563eb"),
            tags=["کار", "مهم"],
        )
        hidden = service.create(other_id, NoteDraft(title="دیگر"))
        assert created is not None
        assert created.color == "#2563EB"
        assert "متن فارسی" in created.body_plain
        assert service.count(owner_id) == 1
        assert service.get(other_id, created.id) is None
        assert {tag.name for tag in service.list_note_tags(owner_id, created.id)} == {"کار", "مهم"}

        assert service.set_favorite(owner_id, created.id, True)
        assert service.set_pinned(owner_id, created.id, True)
        assert service.count(owner_id, favorites_only=True) == 1
        listed = service.list_notes(owner_id, query="فارسی")
        assert [note.id for note in listed] == [created.id]

        copy = service.duplicate(owner_id, created.id)
        assert copy is not None
        assert copy.title.endswith("(رونوشت)")
        assert service.count(owner_id) == 2

        assert service.set_archived(owner_id, created.id, True)
        assert service.count(owner_id) == 1
        assert service.count(owner_id, view="archived") == 1

        assert service.soft_delete_many(owner_id, [created.id, hidden.id]) == 1
        assert service.get(owner_id, created.id) is None
        trashed = service.get(owner_id, created.id, include_deleted=True)
        assert trashed is not None
        assert trashed.deleted_at_utc is not None
        assert service.restore(owner_id, created.id)
        assert service.soft_delete_many(owner_id, [created.id]) == 1
        assert service.permanently_delete(owner_id, created.id)
        assert service.get(owner_id, created.id, include_deleted=True) is None
    finally:
        engine.dispose()


def test_builtin_templates_are_immutable_and_user_templates_are_profile_scoped(
    tmp_path: Path,
) -> None:
    engine, service, owner_id, other_id = _service_for(tmp_path)
    try:
        templates = service.list_templates(owner_id)
        builtins = [item for item in templates if item.is_builtin]
        assert {item.kind for item in builtins} == {"blank", "meeting", "checklist", "journal"}
        meeting = next(item for item in builtins if item.kind == "meeting")
        with pytest.raises(NoteValidationError, match="cannot be edited"):
            service.update_template(
                owner_id,
                meeting.id,
                NoteTemplateDraft("تغییر", "<p>x</p>"),
            )
        with pytest.raises(NoteValidationError, match="cannot be deleted"):
            service.delete_template(owner_id, meeting.id)

        custom = service.create_template(
            owner_id,
            NoteTemplateDraft("قالب من", "<p>الگو</p>"),
        )
        assert custom.profile_id == owner_id
        assert service.get_template(other_id, custom.id) is None
        assert service.delete_template(owner_id, custom.id)
    finally:
        engine.dispose()


def test_recovery_snapshot_survives_until_successful_save(tmp_path: Path) -> None:
    engine, service, owner_id, _other_id = _service_for(tmp_path)
    try:
        note = service.create(owner_id, NoteDraft(title="پیش‌نویس"))
        service.save_recovery(
            owner_id,
            note_id=note.id,
            title="بازیابی",
            body_html="<p>متن ناتمام</p>",
            category_id=None,
            color=None,
            tags=["فوری"],
            is_favorite=False,
            is_pinned=True,
            is_archived=False,
        )
        snapshot = service.get_recovery(owner_id)
        assert snapshot is not None
        assert snapshot.title == "بازیابی"
        assert snapshot.tags == ("فوری",)

        saved = service.save_note(
            owner_id,
            NoteDraft(title=snapshot.title, body_html=snapshot.body_html, is_pinned=True),
            note_id=note.id,
            tags=snapshot.tags,
        )
        assert saved is not None
        assert saved.title == "بازیابی"
        assert service.get_recovery(owner_id) is None
    finally:
        engine.dispose()


def test_note_relations_cannot_cross_profiles(tmp_path: Path) -> None:
    engine = create_database_engine(tmp_path / "note-isolation.sqlite3")
    try:
        upgrade_database(engine)
        sessions = create_session_factory(engine)
        with sessions.begin() as session:
            session.add_all(
                [
                    Profile(id="profile-a", name="A", normalized_name="a"),
                    Profile(id="profile-b", name="B", normalized_name="b"),
                ]
            )
            session.flush()
            session.add_all(
                [
                    NoteCategory(
                        profile_id="profile-b",
                        name="Other",
                        normalized_name="other",
                    ),
                    NoteTag(profile_id="profile-b", name="Private", normalized_name="private"),
                ]
            )
            session.flush()
            session.add(
                Note(
                    profile_id="profile-a",
                    title="A note",
                    title_normalized="a note",
                    body_html="",
                    body_plain="",
                )
            )

        with sessions() as session:
            category_id = session.scalar(
                select(NoteCategory.id).where(NoteCategory.profile_id == "profile-b")
            )
            tag_id = session.scalar(select(NoteTag.id).where(NoteTag.profile_id == "profile-b"))
            note_id = session.scalar(select(Note.id).where(Note.profile_id == "profile-a"))
            assert category_id is not None
            assert tag_id is not None
            assert note_id is not None
            session.add(
                Note(
                    profile_id="profile-a",
                    title="Cross",
                    title_normalized="cross",
                    body_html="",
                    body_plain="",
                    category_id=category_id,
                )
            )
            with pytest.raises(IntegrityError):
                session.flush()
            session.rollback()
            session.add(NoteTagRelation(profile_id="profile-a", note_id=note_id, tag_id=tag_id))
            with pytest.raises(IntegrityError):
                session.flush()
            session.rollback()
        assert "notes" in inspect(engine).get_table_names()
    finally:
        engine.dispose()
