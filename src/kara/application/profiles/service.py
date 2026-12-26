"""Local profile lifecycle use cases with explicit ownership boundaries."""

from sqlalchemy.orm import Session, sessionmaker

from kara.domain.profiles import ProfileValidationError, validate_profile_name
from kara.infrastructure.database.models.profile import Profile
from kara.infrastructure.database.repositories.profiles import ProfileRepository


class ProfileService:
    """Create, rename, deactivate, and select local KARA profiles."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        repository: ProfileRepository | None = None,
    ) -> None:
        self._sessions = sessions
        self._repository = repository or ProfileRepository()

    def list_active(self) -> list[Profile]:
        """Return every active local profile."""
        with self._sessions() as session:
            return self._repository.list_active(session)

    def get_active(self, profile_id: str) -> Profile | None:
        """Return one active profile, or ``None`` when it is missing."""
        with self._sessions() as session:
            return self._repository.get_active(session, profile_id)

    def create(self, name: str) -> Profile:
        """Create a new isolated local profile."""
        try:
            validate_profile_name(name)
        except ProfileValidationError:
            raise
        with self._sessions.begin() as session:
            return self._repository.create(session, name)

    def rename(self, profile_id: str, name: str) -> Profile | None:
        """Rename an active profile."""
        with self._sessions.begin() as session:
            return self._repository.rename(session, profile_id, name)

    def deactivate(self, profile_id: str) -> bool:
        """Deactivate a profile without deleting owned records."""
        with self._sessions.begin() as session:
            return self._repository.deactivate(session, profile_id)

    def touch(self, profile_id: str) -> None:
        """Mark a profile as recently used."""
        with self._sessions.begin() as session:
            self._repository.touch(session, profile_id)

    def resolve_startup_profile(self, preferred_id: str | None) -> Profile:
        """Return the preferred active profile or fall back to the default profile."""
        with self._sessions.begin() as session:
            if preferred_id:
                preferred = self._repository.get_active(session, preferred_id)
                if preferred is not None:
                    self._repository.touch(session, preferred.id)
                    return preferred
            profile = self._repository.ensure_default_profile(session)
            self._repository.touch(session, profile.id)
            return profile
