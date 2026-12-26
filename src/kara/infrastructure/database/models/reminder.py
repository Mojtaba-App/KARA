"""Profile-scoped reminder persistence model."""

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


class Reminder(Base):
    """A profile-owned reminder with UTC due time and local recurrence intent."""

    __tablename__ = "reminders"
    __table_args__ = (
        ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        UniqueConstraint("profile_id", "id", name="uq_reminders_profile_id"),
        CheckConstraint("length(trim(title)) > 0", name="ck_reminders_title_nonempty"),
        CheckConstraint("length(trim(timezone_id)) > 0", name="ck_reminders_timezone_nonempty"),
        Index("ix_reminders_profile_due", "profile_id", "due_at_utc"),
        Index("ix_reminders_profile_completed", "profile_id", "is_completed"),
        Index("ix_reminders_profile_deleted", "profile_id", "deleted_at_utc"),
        Index("ix_reminders_profile_title", "profile_id", "title_normalized"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(String(36), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    title_normalized: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    due_at_utc: Mapped[int] = mapped_column(Integer, nullable=False)
    timezone_id: Mapped[str] = mapped_column(String(64), nullable=False)
    local_year: Mapped[int] = mapped_column(Integer, nullable=False)
    local_month: Mapped[int] = mapped_column(Integer, nullable=False)
    local_day: Mapped[int] = mapped_column(Integer, nullable=False)
    local_hour: Mapped[int] = mapped_column(Integer, nullable=False)
    local_minute: Mapped[int] = mapped_column(Integer, nullable=False)
    recurrence_json: Mapped[str] = mapped_column(Text, nullable=False)
    notify_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    completed_at_utc: Mapped[int | None] = mapped_column(Integer, nullable=True)
    snoozed_until_utc: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_notified_at_utc: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)
    updated_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)
    deleted_at_utc: Mapped[int | None] = mapped_column(Integer, nullable=True)
