"""Global, non-personal application metadata model."""

from sqlalchemy import Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from kara.infrastructure.database.models.base import Base


class ApplicationMetadata(Base):
    """Versioned key/value metadata not owned by a local profile."""

    __tablename__ = "application_metadata"

    key: Mapped[str] = mapped_column(String(255), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at_utc: Mapped[int] = mapped_column(Integer, nullable=False)
