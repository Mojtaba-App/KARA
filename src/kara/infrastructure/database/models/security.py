"""Application-lock hashes; plaintext secrets are never stored."""

from sqlalchemy import Boolean, CheckConstraint, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from kara.infrastructure.database.models.base import Base


class AppLock(Base):
    """Singleton lock record for the local installation."""

    __tablename__ = "app_lock"
    __table_args__ = (CheckConstraint("id = 1", name="ck_app_lock_singleton"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False, default="")
    recovery_hash: Mapped[str] = mapped_column(Text, nullable=False, default="")
    failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at_utc: Mapped[int] = mapped_column(Integer, nullable=False)
    algorithm: Mapped[str] = mapped_column(String(40), nullable=False, default="argon2id")
