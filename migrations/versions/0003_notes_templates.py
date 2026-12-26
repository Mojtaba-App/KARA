"""Add profile-scoped notes, templates, tags, and interrupted-save recovery.

Revision ID: 0003_notes_templates
Revises: 0002_profiles_contacts
"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0003_notes_templates"
down_revision: str | None = "0002_profiles_contacts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BUILTIN_TEMPLATES = (
    ("یادداشت خالی", "یادداشت خالی", "<p></p>", "", "blank"),
    (
        "صورتجلسه",
        "صورتجلسه",
        "<h2>صورتجلسه</h2><p>تاریخ:</p><p>حاضرین:</p><p>دستور جلسه:</p><p>تصمیم‌ها:</p>",
        "صورتجلسه تاریخ: حاضرین: دستور جلسه: تصمیم‌ها:",
        "meeting",
    ),
    (
        "فهرست کارها",
        "فهرست کارها",
        "<h2>فهرست کارها</h2><ul><li>مورد اول</li><li>مورد دوم</li></ul>",
        "فهرست کارها مورد اول مورد دوم",
        "checklist",
    ),
    (
        "یادداشت روزانه",
        "یادداشت روزانه",
        "<h2>یادداشت روزانه</h2><p>امروز:</p><p>کارهای انجام‌شده:</p><p>یادداشت‌ها:</p>",
        "یادداشت روزانه امروز: کارهای انجام‌شده: یادداشت‌ها:",
        "journal",
    ),
)


def upgrade() -> None:
    """Create note tables and seed immutable built-in templates."""
    op.create_table(
        "note_categories",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("normalized_name", sa.String(length=100), nullable=False),
        sa.Column("color", sa.String(length=7), nullable=True),
        sa.Column("created_at_utc", sa.Integer(), nullable=False),
        sa.Column("updated_at_utc", sa.Integer(), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_note_category_name_nonempty"),
        sa.ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile_id", "id", name="uq_note_category_profile_id"),
        sa.UniqueConstraint("profile_id", "normalized_name", name="uq_note_category_name"),
    )
    op.create_table(
        "notes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("title_normalized", sa.String(length=200), nullable=False),
        sa.Column("body_html", sa.Text(), nullable=False),
        sa.Column("body_plain", sa.Text(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=True),
        sa.Column("color", sa.String(length=7), nullable=True),
        sa.Column("is_favorite", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("is_pinned", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("is_archived", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at_utc", sa.Integer(), nullable=False),
        sa.Column("updated_at_utc", sa.Integer(), nullable=False),
        sa.Column("deleted_at_utc", sa.Integer(), nullable=True),
        sa.CheckConstraint("length(trim(title)) > 0", name="ck_notes_title_nonempty"),
        sa.ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["profile_id", "category_id"],
            ["note_categories.profile_id", "note_categories.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile_id", "id", name="uq_notes_profile_id"),
    )
    op.create_index("ix_notes_profile_deleted", "notes", ["profile_id", "deleted_at_utc"])
    op.create_index("ix_notes_profile_archived", "notes", ["profile_id", "is_archived"])
    op.create_index("ix_notes_profile_favorite", "notes", ["profile_id", "is_favorite"])
    op.create_index("ix_notes_profile_pinned", "notes", ["profile_id", "is_pinned"])
    op.create_index("ix_notes_profile_updated", "notes", ["profile_id", "updated_at_utc"])
    op.create_index("ix_notes_profile_title", "notes", ["profile_id", "title_normalized"])
    op.create_table(
        "note_tags",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("normalized_name", sa.String(length=100), nullable=False),
        sa.Column("color", sa.String(length=7), nullable=True),
        sa.Column("created_at_utc", sa.Integer(), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_note_tag_name_nonempty"),
        sa.ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile_id", "id", name="uq_note_tag_profile_id"),
        sa.UniqueConstraint("profile_id", "normalized_name", name="uq_note_tag_name"),
    )
    op.create_table(
        "note_tag_relations",
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("note_id", sa.Integer(), nullable=False),
        sa.Column("tag_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["profile_id", "note_id"],
            ["notes.profile_id", "notes.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["profile_id", "tag_id"],
            ["note_tags.profile_id", "note_tags.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("profile_id", "note_id", "tag_id"),
    )
    op.create_index("ix_note_tag_relations_tag", "note_tag_relations", ["profile_id", "tag_id"])
    op.create_table(
        "note_templates",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("profile_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("normalized_title", sa.String(length=120), nullable=False),
        sa.Column("body_html", sa.Text(), nullable=False),
        sa.Column("body_plain", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("is_builtin", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at_utc", sa.Integer(), nullable=False),
        sa.Column("updated_at_utc", sa.Integer(), nullable=False),
        sa.CheckConstraint("length(trim(title)) > 0", name="ck_note_template_title_nonempty"),
        sa.CheckConstraint(
            "(is_builtin = 1 AND profile_id IS NULL) OR "
            "(is_builtin = 0 AND profile_id IS NOT NULL)",
            name="ck_note_template_builtin_scope",
        ),
        sa.ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile_id", "id", name="uq_note_template_profile_id"),
    )
    op.create_index(
        "ix_note_templates_profile",
        "note_templates",
        ["profile_id", "normalized_title"],
    )
    op.create_table(
        "note_recovery",
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("note_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body_html", sa.Text(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=True),
        sa.Column("color", sa.String(length=7), nullable=True),
        sa.Column("tags_json", sa.Text(), nullable=False),
        sa.Column("is_favorite", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("is_pinned", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("is_archived", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("updated_at_utc", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("profile_id"),
    )

    now = int(datetime.now(UTC).timestamp())
    templates = sa.table(
        "note_templates",
        sa.column("profile_id", sa.String),
        sa.column("title", sa.String),
        sa.column("normalized_title", sa.String),
        sa.column("body_html", sa.Text),
        sa.column("body_plain", sa.Text),
        sa.column("kind", sa.String),
        sa.column("is_builtin", sa.Boolean),
        sa.column("created_at_utc", sa.Integer),
        sa.column("updated_at_utc", sa.Integer),
    )
    op.bulk_insert(
        templates,
        [
            {
                "profile_id": None,
                "title": title,
                "normalized_title": normalized,
                "body_html": body_html,
                "body_plain": body_plain,
                "kind": kind,
                "is_builtin": True,
                "created_at_utc": now,
                "updated_at_utc": now,
            }
            for title, normalized, body_html, body_plain, kind in _BUILTIN_TEMPLATES
        ],
    )


def downgrade() -> None:
    """Drop note tables in reverse dependency order."""
    op.drop_table("note_recovery")
    op.drop_index("ix_note_templates_profile", table_name="note_templates")
    op.drop_table("note_templates")
    op.drop_index("ix_note_tag_relations_tag", table_name="note_tag_relations")
    op.drop_table("note_tag_relations")
    op.drop_table("note_tags")
    for index_name in (
        "ix_notes_profile_title",
        "ix_notes_profile_updated",
        "ix_notes_profile_pinned",
        "ix_notes_profile_favorite",
        "ix_notes_profile_archived",
        "ix_notes_profile_deleted",
    ):
        op.drop_index(index_name, table_name="notes")
    op.drop_table("notes")
    op.drop_table("note_categories")
