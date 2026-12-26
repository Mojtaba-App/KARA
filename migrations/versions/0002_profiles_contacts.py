"""Add local profiles and profile-scoped contact records.

Revision ID: 0002_profiles_contacts
Revises: 0001_application_metadata
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_profiles_contacts"
down_revision: str | None = "0001_application_metadata"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the initial profile and contact schema without changing old data."""
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("normalized_name", sa.String(length=80), nullable=False),
        sa.Column("created_at_utc", sa.Integer(), nullable=False),
        sa.Column("last_used_at_utc", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_users_name_nonempty"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("normalized_name", name="uq_users_normalized_name"),
    )
    op.create_table(
        "contact_categories",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("normalized_name", sa.String(length=100), nullable=False),
        sa.Column("color", sa.String(length=7), nullable=True),
        sa.Column("created_at_utc", sa.Integer(), nullable=False),
        sa.Column("updated_at_utc", sa.Integer(), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_contact_category_name_nonempty"),
        sa.ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile_id", "id", name="uq_contact_category_profile_id"),
        sa.UniqueConstraint("profile_id", "normalized_name", name="uq_contact_category_name"),
    )
    op.create_table(
        "contacts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("first_name", sa.String(length=100), nullable=False),
        sa.Column("last_name", sa.String(length=100), nullable=False),
        sa.Column("name_normalized", sa.String(length=512), nullable=False),
        sa.Column("organization_normalized", sa.String(length=320), nullable=False),
        sa.Column("mobile_number", sa.String(length=80), nullable=False),
        sa.Column("mobile_normalized", sa.String(length=160), nullable=False),
        sa.Column("landline_number", sa.String(length=80), nullable=False),
        sa.Column("landline_normalized", sa.String(length=160), nullable=False),
        sa.Column("extension", sa.String(length=32), nullable=False),
        sa.Column("organization", sa.String(length=160), nullable=False),
        sa.Column("department", sa.String(length=120), nullable=False),
        sa.Column("job_title", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("email_normalized", sa.String(length=320), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=True),
        sa.Column("is_favorite", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at_utc", sa.Integer(), nullable=False),
        sa.Column("updated_at_utc", sa.Integer(), nullable=False),
        sa.Column("last_viewed_at_utc", sa.Integer(), nullable=True),
        sa.Column("deleted_at_utc", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "length(trim(first_name)) > 0 OR length(trim(last_name)) > 0",
            name="ck_contacts_display_name_required",
        ),
        sa.ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["profile_id", "category_id"],
            ["contact_categories.profile_id", "contact_categories.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile_id", "id", name="uq_contacts_profile_id"),
    )
    op.create_index("ix_contacts_profile_deleted", "contacts", ["profile_id", "deleted_at_utc"])
    op.create_index(
        "ix_contacts_profile_name", "contacts", ["profile_id", "last_name", "first_name"]
    )
    op.create_index("ix_contacts_profile_favorite", "contacts", ["profile_id", "is_favorite"])
    op.create_index("ix_contacts_profile_mobile", "contacts", ["profile_id", "mobile_normalized"])
    op.create_index("ix_contacts_profile_email", "contacts", ["profile_id", "email_normalized"])
    op.create_index(
        "ix_contacts_profile_name_organization",
        "contacts",
        ["profile_id", "name_normalized", "organization_normalized"],
    )
    op.create_index("ix_contacts_profile_updated", "contacts", ["profile_id", "updated_at_utc"])
    op.create_table(
        "contact_custom_fields",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("contact_id", sa.Integer(), nullable=False),
        sa.Column("field_key", sa.String(length=80), nullable=False),
        sa.Column("normalized_key", sa.String(length=80), nullable=False),
        sa.Column("label", sa.String(length=100), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("value_kind", sa.String(length=20), nullable=False),
        sa.Column("created_at_utc", sa.Integer(), nullable=False),
        sa.Column("updated_at_utc", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "length(trim(field_key)) > 0", name="ck_contact_custom_field_key_nonempty"
        ),
        sa.CheckConstraint(
            "length(trim(label)) > 0", name="ck_contact_custom_field_label_nonempty"
        ),
        sa.ForeignKeyConstraint(
            ["profile_id", "contact_id"],
            ["contacts.profile_id", "contacts.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "profile_id", "contact_id", "normalized_key", name="uq_contact_custom_field_key"
        ),
    )
    op.create_index(
        "ix_contact_custom_fields_contact",
        "contact_custom_fields",
        ["profile_id", "contact_id"],
    )
    op.create_table(
        "contact_tags",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("normalized_name", sa.String(length=100), nullable=False),
        sa.Column("color", sa.String(length=7), nullable=True),
        sa.Column("created_at_utc", sa.Integer(), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_contact_tag_name_nonempty"),
        sa.ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile_id", "id", name="uq_contact_tag_profile_id"),
        sa.UniqueConstraint("profile_id", "normalized_name", name="uq_contact_tag_name"),
    )
    op.create_table(
        "contact_tag_relations",
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("contact_id", sa.Integer(), nullable=False),
        sa.Column("tag_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["profile_id", "contact_id"],
            ["contacts.profile_id", "contacts.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["profile_id", "tag_id"],
            ["contact_tags.profile_id", "contact_tags.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("profile_id", "contact_id", "tag_id"),
    )
    op.create_index(
        "ix_contact_tag_relations_tag",
        "contact_tag_relations",
        ["profile_id", "tag_id"],
    )


def downgrade() -> None:
    """Drop contact data tables in reverse dependency order."""
    op.drop_index("ix_contact_tag_relations_tag", table_name="contact_tag_relations")
    op.drop_table("contact_tag_relations")
    op.drop_table("contact_tags")
    op.drop_index("ix_contact_custom_fields_contact", table_name="contact_custom_fields")
    op.drop_table("contact_custom_fields")
    for index_name in (
        "ix_contacts_profile_updated",
        "ix_contacts_profile_email",
        "ix_contacts_profile_mobile",
        "ix_contacts_profile_name_organization",
        "ix_contacts_profile_favorite",
        "ix_contacts_profile_name",
        "ix_contacts_profile_deleted",
    ):
        op.drop_index(index_name, table_name="contacts")
    op.drop_table("contacts")
    op.drop_table("contact_categories")
    op.drop_table("users")
