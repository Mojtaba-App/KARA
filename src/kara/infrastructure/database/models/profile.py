"""Local KARA profile model, distinct from operating-system accounts."""

from datetime import UTC, datetime

from sqlalchemy import Boolean, CheckConstraint, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from kara.infrastructure.database.models.base import Base


def _utc_now_seconds() -> int:
    return int(datetime.now(UTC).timestamp())


class Profile(Base):
    """A local data owner used to scope all productivity records."""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("normalized_name", name="uq_users_normalized_name"),
        CheckConstraint("length(trim(name)) > 0", name="ck_users_name_nonempty"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)
    last_used_at_utc: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
