"""Add profile-owned preferences and dashboard layouts.

Revision ID: 0005_preferences_dashboard
Revises: 0004_reminders_activity
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_preferences_dashboard"
down_revision: str | None = "0004_reminders_activity"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create preference and dashboard layout tables."""
    op.create_table(
        "user_preferences",
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("value_json", sa.Text(), nullable=False),
        sa.Column("updated_at_utc", sa.Integer(), nullable=False),
        sa.CheckConstraint("length(trim(key)) > 0", name="ck_user_preferences_key_nonempty"),
        sa.ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("profile_id", "key"),
    )
    op.create_table(
        "dashboard_layouts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("layout_json", sa.Text(), nullable=False),
        sa.Column("is_default", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at_utc", sa.Integer(), nullable=False),
        sa.Column("updated_at_utc", sa.Integer(), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_dashboard_layouts_name_nonempty"),
        sa.ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile_id", "name", name="uq_dashboard_layouts_profile_name"),
        sa.UniqueConstraint("profile_id", "id", name="uq_dashboard_layouts_profile_id"),
    )
    op.create_index(
        "ix_dashboard_layouts_profile_default",
        "dashboard_layouts",
        ["profile_id", "is_default"],
    )


def downgrade() -> None:
    """Drop dashboard layout and preference tables."""
    op.drop_index("ix_dashboard_layouts_profile_default", table_name="dashboard_layouts")
    op.drop_table("dashboard_layouts")
    op.drop_table("user_preferences")
