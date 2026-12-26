"""Profile-scoped, non-sensitive activity log model."""

from datetime import UTC, datetime

from sqlalchemy import ForeignKeyConstraint, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from kara.infrastructure.database.models.base import Base


def _utc_now_seconds() -> int:
    return int(datetime.now(UTC).timestamp())


class ActivityLog(Base):
    """A profile-owned activity event that stores identifiers rather than content."""

    __tablename__ = "activity_logs"
    __table_args__ = (
        ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        Index("ix_activity_logs_profile_time", "profile_id", "created_at_utc"),
        Index("ix_activity_logs_profile_entity", "profile_id", "entity_type", "entity_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(String(36), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)
