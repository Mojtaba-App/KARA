"""Profile-scoped note, category, tag, template, and recovery models."""

from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from kara.infrastructure.database.models.base import Base


def _utc_now_seconds() -> int:
    return int(datetime.now(UTC).timestamp())


class NoteCategory(Base):
    """A profile-owned label that can be assigned to notes."""

    __tablename__ = "note_categories"
    __table_args__ = (
        ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        UniqueConstraint("profile_id", "normalized_name", name="uq_note_category_name"),
        UniqueConstraint("profile_id", "id", name="uq_note_category_profile_id"),
        CheckConstraint("length(trim(name)) > 0", name="ck_note_category_name_nonempty"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(String(36), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(100), nullable=False)
    color: Mapped[str | None] = mapped_column(String(7), nullable=True)
    created_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)
    updated_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)


class Note(Base):
    """A profile-owned note with constrained HTML and a plain-text search projection."""

    __tablename__ = "notes"
    __table_args__ = (
        ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(
            ["profile_id", "category_id"],
            ["note_categories.profile_id", "note_categories.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("profile_id", "id", name="uq_notes_profile_id"),
        CheckConstraint("length(trim(title)) > 0", name="ck_notes_title_nonempty"),
        Index("ix_notes_profile_deleted", "profile_id", "deleted_at_utc"),
        Index("ix_notes_profile_archived", "profile_id", "is_archived"),
        Index("ix_notes_profile_favorite", "profile_id", "is_favorite"),
        Index("ix_notes_profile_pinned", "profile_id", "is_pinned"),
        Index("ix_notes_profile_updated", "profile_id", "updated_at_utc"),
        Index("ix_notes_profile_title", "profile_id", "title_normalized"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(String(36), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    title_normalized: Mapped[str] = mapped_column(String(200), nullable=False)
    body_html: Mapped[str] = mapped_column(Text, nullable=False, default="")
    body_plain: Mapped[str] = mapped_column(Text, nullable=False, default="")
    category_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    color: Mapped[str | None] = mapped_column(String(7), nullable=True)
    is_favorite: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)
    updated_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)
    deleted_at_utc: Mapped[int | None] = mapped_column(Integer, nullable=True)


class NoteTag(Base):
    """A profile-owned tag usable by any number of that profile's notes."""

    __tablename__ = "note_tags"
    __table_args__ = (
        ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        UniqueConstraint("profile_id", "normalized_name", name="uq_note_tag_name"),
        UniqueConstraint("profile_id", "id", name="uq_note_tag_profile_id"),
        CheckConstraint("length(trim(name)) > 0", name="ck_note_tag_name_nonempty"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(String(36), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(100), nullable=False)
    color: Mapped[str | None] = mapped_column(String(7), nullable=True)
    created_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)


class NoteTagRelation(Base):
    """Many-to-many note/tag link guarded against cross-profile relations."""

    __tablename__ = "note_tag_relations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["profile_id", "note_id"],
            ["notes.profile_id", "notes.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["profile_id", "tag_id"],
            ["note_tags.profile_id", "note_tags.id"],
            ondelete="CASCADE",
        ),
        Index("ix_note_tag_relations_tag", "profile_id", "tag_id"),
    )

    profile_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    note_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tag_id: Mapped[int] = mapped_column(Integer, primary_key=True)


class NoteTemplate(Base):
    """A reusable note body; built-in rows are global and immutable."""

    __tablename__ = "note_templates"
    __table_args__ = (
        ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        UniqueConstraint("profile_id", "id", name="uq_note_template_profile_id"),
        CheckConstraint("length(trim(title)) > 0", name="ck_note_template_title_nonempty"),
        CheckConstraint(
            "(is_builtin = 1 AND profile_id IS NULL) OR "
            "(is_builtin = 0 AND profile_id IS NOT NULL)",
            name="ck_note_template_builtin_scope",
        ),
        Index("ix_note_templates_profile", "profile_id", "normalized_title"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    normalized_title: Mapped[str] = mapped_column(String(120), nullable=False)
    body_html: Mapped[str] = mapped_column(Text, nullable=False, default="")
    body_plain: Mapped[str] = mapped_column(Text, nullable=False, default="")
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="user")
    is_builtin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)
    updated_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)


class NoteRecovery(Base):
    """One unsaved editor snapshot per profile for interrupted-save recovery."""

    __tablename__ = "note_recovery"
    __table_args__ = (ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="CASCADE"),)

    profile_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    note_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    body_html: Mapped[str] = mapped_column(Text, nullable=False, default="")
    category_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    color: Mapped[str | None] = mapped_column(String(7), nullable=True)
    tags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    is_favorite: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)
