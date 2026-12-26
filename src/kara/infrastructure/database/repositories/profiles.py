"""Profile lookup, creation, and first-run bootstrap."""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from kara.domain.profiles import validate_profile_name
from kara.infrastructure.database.models.profile import Profile


def _utc_now_seconds() -> int:
    return int(datetime.now(UTC).timestamp())


class ProfileRepository:
    """Persistence operations for local profile identity records."""

    DEFAULT_PROFILE_NAME = "Default"

    @classmethod
    def ensure_default_profile(
        cls,
        session: Session,
        name: str = DEFAULT_PROFILE_NAME,
    ) -> Profile:
        """Create the initial local profile once and return it for startup context.

        The unique normalized-name conflict is ignored so concurrent application
        starts cannot create duplicate default profiles.
        """
        cleaned_name, normalized_name = validate_profile_name(name)

        statement = (
            sqlite_insert(Profile)
            .values(
                id=str(uuid4()),
                name=cleaned_name,
                normalized_name=normalized_name,
                is_active=True,
            )
            .on_conflict_do_nothing(index_elements=["normalized_name"])
        )
        session.execute(statement)
        profile = session.scalar(select(Profile).where(Profile.normalized_name == normalized_name))
        if profile is None:
            raise RuntimeError("The local default profile could not be initialized.")
        return profile

    @staticmethod
    def get_active(session: Session, profile_id: str) -> Profile | None:
        """Return an active profile by id, never an unscoped profile list."""
        return session.scalar(
            select(Profile).where(Profile.id == profile_id, Profile.is_active.is_(True))
        )

    @staticmethod
    def list_active(session: Session) -> list[Profile]:
        """Return active local profiles ordered by display name."""
        return list(
            session.scalars(
                select(Profile).where(Profile.is_active.is_(True)).order_by(Profile.name)
            )
        )

    @staticmethod
    def create(session: Session, name: str) -> Profile:
        """Create one additional active local profile."""
        cleaned_name, normalized_name = validate_profile_name(name)
        existing = session.scalar(select(Profile).where(Profile.normalized_name == normalized_name))
        if existing is not None:
            raise ValueError("پروفایلی با این نام از قبل وجود دارد.")
        profile = Profile(
            id=str(uuid4()),
            name=cleaned_name,
            normalized_name=normalized_name,
            is_active=True,
        )
        session.add(profile)
        session.flush()
        return profile

    @staticmethod
    def rename(session: Session, profile_id: str, name: str) -> Profile | None:
        """Rename an active profile when the new name is unique."""
        profile = ProfileRepository.get_active(session, profile_id)
        if profile is None:
            return None
        cleaned_name, normalized_name = validate_profile_name(name)
        conflict = session.scalar(
            select(Profile).where(
                Profile.normalized_name == normalized_name,
                Profile.id != profile_id,
            )
        )
        if conflict is not None:
            raise ValueError("پروفایلی با این نام از قبل وجود دارد.")
        profile.name = cleaned_name
        profile.normalized_name = normalized_name
        return profile

    @staticmethod
    def deactivate(session: Session, profile_id: str) -> bool:
        """Deactivate a profile while leaving owned rows in place."""
        profile = ProfileRepository.get_active(session, profile_id)
        if profile is None:
            return False
        active_count = len(ProfileRepository.list_active(session))
        if active_count <= 1:
            raise ValueError("آخرین پروفایل فعال را نمی‌توان غیرفعال کرد.")
        profile.is_active = False
        return True

    @staticmethod
    def touch(session: Session, profile_id: str) -> None:
        """Record that a profile was selected as the active local identity."""
        profile = ProfileRepository.get_active(session, profile_id)
        if profile is None:
            raise LookupError("پروفایل فعال پیدا نشد.")
        profile.last_used_at_utc = _utc_now_seconds()
