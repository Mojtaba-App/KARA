"""Profile-owned preference and dashboard layout models."""

from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from kara.infrastructure.database.models.base import Base


def _utc_now_seconds() -> int:
    return int(datetime.now(UTC).timestamp())


class UserPreference(Base):
    """One validated non-secret preference value owned by a local profile."""

    __tablename__ = "user_preferences"
    __table_args__ = (
        ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        CheckConstraint("length(trim(key)) > 0", name="ck_user_preferences_key_nonempty"),
    )

    profile_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)


class DashboardLayoutRecord(Base):
    """A named, schema-validated dashboard layout owned by one profile."""

    __tablename__ = "dashboard_layouts"
    __table_args__ = (
        ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        UniqueConstraint("profile_id", "name", name="uq_dashboard_layouts_profile_name"),
        UniqueConstraint("profile_id", "id", name="uq_dashboard_layouts_profile_id"),
        CheckConstraint("length(trim(name)) > 0", name="ck_dashboard_layouts_name_nonempty"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(String(36), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    layout_json: Mapped[str] = mapped_column(Text, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)
    updated_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)
