"""Global backup history rows without personal record contents."""

from sqlalchemy import CheckConstraint, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from kara.infrastructure.database.models.base import Base


class BackupHistory(Base):
    """One backup or restore event recorded for the local installation."""

    __tablename__ = "backup_history"
    __table_args__ = (
        CheckConstraint("length(trim(kind)) > 0", name="ck_backup_history_kind_nonempty"),
        CheckConstraint("length(trim(status)) > 0", name="ck_backup_history_status_nonempty"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    path: Mapped[str] = mapped_column(String(500), nullable=False)
    schema_revision: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at_utc: Mapped[int] = mapped_column(Integer, nullable=False)
