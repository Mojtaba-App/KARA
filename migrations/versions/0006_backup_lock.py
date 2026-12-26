"""Add backup history and application-lock tables.

Revision ID: 0006_backup_lock
Revises: 0005_preferences_dashboard
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_backup_lock"
down_revision: str | None = "0005_preferences_dashboard"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create installation-wide backup history and lock tables."""
    op.create_table(
        "backup_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("path", sa.String(length=500), nullable=False),
        sa.Column("schema_revision", sa.String(length=80), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("created_at_utc", sa.Integer(), nullable=False),
        sa.CheckConstraint("length(trim(kind)) > 0", name="ck_backup_history_kind_nonempty"),
        sa.CheckConstraint("length(trim(status)) > 0", name="ck_backup_history_status_nonempty"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "app_lock",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("recovery_hash", sa.Text(), nullable=False),
        sa.Column("failed_attempts", sa.Integer(), nullable=False),
        sa.Column("locked_until_utc", sa.Integer(), nullable=False),
        sa.Column("updated_at_utc", sa.Integer(), nullable=False),
        sa.Column("algorithm", sa.String(length=40), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_app_lock_singleton"),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    """Drop Phase 10 backup and lock tables."""
    op.drop_table("app_lock")
    op.drop_table("backup_history")
