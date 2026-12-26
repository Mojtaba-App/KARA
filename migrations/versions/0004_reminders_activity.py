"""Add profile-scoped reminders and non-sensitive activity logs.

Revision ID: 0004_reminders_activity
Revises: 0003_notes_templates
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_reminders_activity"
down_revision: str | None = "0003_notes_templates"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create reminder and activity tables with profile-scoped indexes."""
    op.create_table(
        "reminders",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("title_normalized", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("due_at_utc", sa.Integer(), nullable=False),
        sa.Column("timezone_id", sa.String(length=64), nullable=False),
        sa.Column("local_year", sa.Integer(), nullable=False),
        sa.Column("local_month", sa.Integer(), nullable=False),
        sa.Column("local_day", sa.Integer(), nullable=False),
        sa.Column("local_hour", sa.Integer(), nullable=False),
        sa.Column("local_minute", sa.Integer(), nullable=False),
        sa.Column("recurrence_json", sa.Text(), nullable=False),
        sa.Column("notify_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("is_completed", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("completed_at_utc", sa.Integer(), nullable=True),
        sa.Column("snoozed_until_utc", sa.Integer(), nullable=True),
        sa.Column("last_notified_at_utc", sa.Integer(), nullable=True),
        sa.Column("created_at_utc", sa.Integer(), nullable=False),
        sa.Column("updated_at_utc", sa.Integer(), nullable=False),
        sa.Column("deleted_at_utc", sa.Integer(), nullable=True),
        sa.CheckConstraint("length(trim(title)) > 0", name="ck_reminders_title_nonempty"),
        sa.CheckConstraint(
            "length(trim(timezone_id)) > 0", name="ck_reminders_timezone_nonempty"
        ),
        sa.ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile_id", "id", name="uq_reminders_profile_id"),
    )
    op.create_index("ix_reminders_profile_due", "reminders", ["profile_id", "due_at_utc"])
    op.create_index(
        "ix_reminders_profile_completed", "reminders", ["profile_id", "is_completed"]
    )
    op.create_index("ix_reminders_profile_deleted", "reminders", ["profile_id", "deleted_at_utc"])
    op.create_index("ix_reminders_profile_title", "reminders", ["profile_id", "title_normalized"])
    op.create_table(
        "activity_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("metadata_json", sa.Text(), nullable=False),
        sa.Column("created_at_utc", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_activity_logs_profile_time", "activity_logs", ["profile_id", "created_at_utc"]
    )
    op.create_index(
        "ix_activity_logs_profile_entity",
        "activity_logs",
        ["profile_id", "entity_type", "entity_id"],
    )


def downgrade() -> None:
    """Drop activity and reminder tables."""
    op.drop_index("ix_activity_logs_profile_entity", table_name="activity_logs")
    op.drop_index("ix_activity_logs_profile_time", table_name="activity_logs")
    op.drop_table("activity_logs")
    op.drop_index("ix_reminders_profile_title", table_name="reminders")
    op.drop_index("ix_reminders_profile_deleted", table_name="reminders")
    op.drop_index("ix_reminders_profile_completed", table_name="reminders")
    op.drop_index("ix_reminders_profile_due", table_name="reminders")
    op.drop_table("reminders")
