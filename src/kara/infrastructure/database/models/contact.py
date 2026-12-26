"""Profile-scoped contact, category, tag, and custom-field models."""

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


class ContactCategory(Base):
    """A profile-owned label that can be assigned to contacts."""

    __tablename__ = "contact_categories"
    __table_args__ = (
        ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        UniqueConstraint("profile_id", "normalized_name", name="uq_contact_category_name"),
        UniqueConstraint("profile_id", "id", name="uq_contact_category_profile_id"),
        CheckConstraint("length(trim(name)) > 0", name="ck_contact_category_name_nonempty"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(String(36), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(100), nullable=False)
    color: Mapped[str | None] = mapped_column(String(7), nullable=True)
    created_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)
    updated_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)


class Contact(Base):
    """A professional contact with original and comparison-only phone values."""

    __tablename__ = "contacts"
    __table_args__ = (
        ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(
            ["profile_id", "category_id"],
            ["contact_categories.profile_id", "contact_categories.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("profile_id", "id", name="uq_contacts_profile_id"),
        CheckConstraint(
            "length(trim(first_name)) > 0 OR length(trim(last_name)) > 0",
            name="ck_contacts_display_name_required",
        ),
        Index("ix_contacts_profile_deleted", "profile_id", "deleted_at_utc"),
        Index("ix_contacts_profile_name", "profile_id", "last_name", "first_name"),
        Index("ix_contacts_profile_favorite", "profile_id", "is_favorite"),
        Index("ix_contacts_profile_mobile", "profile_id", "mobile_normalized"),
        Index("ix_contacts_profile_email", "profile_id", "email_normalized"),
        Index(
            "ix_contacts_profile_name_organization",
            "profile_id",
            "name_normalized",
            "organization_normalized",
        ),
        Index("ix_contacts_profile_updated", "profile_id", "updated_at_utc"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(String(36), nullable=False)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    last_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    name_normalized: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    organization_normalized: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    mobile_number: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    mobile_normalized: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    landline_number: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    landline_normalized: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    extension: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    organization: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    department: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    job_title: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    email_normalized: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    address: Mapped[str] = mapped_column(Text, nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    category_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_favorite: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)
    updated_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)
    last_viewed_at_utc: Mapped[int | None] = mapped_column(Integer, nullable=True)
    deleted_at_utc: Mapped[int | None] = mapped_column(Integer, nullable=True)

    @property
    def full_name(self) -> str:
        """Return a display name derived from the stored name components."""
        return " ".join(part for part in (self.first_name, self.last_name) if part)


class ContactCustomField(Base):
    """A profile-scoped, text-valued extension field for one contact."""

    __tablename__ = "contact_custom_fields"
    __table_args__ = (
        ForeignKeyConstraint(
            ["profile_id", "contact_id"],
            ["contacts.profile_id", "contacts.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "profile_id", "contact_id", "normalized_key", name="uq_contact_custom_field_key"
        ),
        Index("ix_contact_custom_fields_contact", "profile_id", "contact_id"),
        CheckConstraint("length(trim(field_key)) > 0", name="ck_contact_custom_field_key_nonempty"),
        CheckConstraint("length(trim(label)) > 0", name="ck_contact_custom_field_label_nonempty"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(String(36), nullable=False)
    contact_id: Mapped[int] = mapped_column(Integer, nullable=False)
    field_key: Mapped[str] = mapped_column(String(80), nullable=False)
    normalized_key: Mapped[str] = mapped_column(String(80), nullable=False)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False, default="")
    value_kind: Mapped[str] = mapped_column(String(20), nullable=False, default="text")
    created_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)
    updated_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)


class ContactTag(Base):
    """A profile-owned tag usable by any number of that profile's contacts."""

    __tablename__ = "contact_tags"
    __table_args__ = (
        ForeignKeyConstraint(["profile_id"], ["users.id"], ondelete="RESTRICT"),
        UniqueConstraint("profile_id", "normalized_name", name="uq_contact_tag_name"),
        UniqueConstraint("profile_id", "id", name="uq_contact_tag_profile_id"),
        CheckConstraint("length(trim(name)) > 0", name="ck_contact_tag_name_nonempty"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(String(36), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(100), nullable=False)
    color: Mapped[str | None] = mapped_column(String(7), nullable=True)
    created_at_utc: Mapped[int] = mapped_column(Integer, nullable=False, default=_utc_now_seconds)


class ContactTagRelation(Base):
    """Many-to-many contact/tag link guarded against cross-profile relations."""

    __tablename__ = "contact_tag_relations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["profile_id", "contact_id"],
            ["contacts.profile_id", "contacts.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["profile_id", "tag_id"],
            ["contact_tags.profile_id", "contact_tags.id"],
            ondelete="CASCADE",
        ),
        Index("ix_contact_tag_relations_tag", "profile_id", "tag_id"),
    )

    profile_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    contact_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tag_id: Mapped[int] = mapped_column(Integer, primary_key=True)
