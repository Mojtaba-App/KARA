"""Profile-scoped preference and dashboard layout persistence."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from kara.infrastructure.database.models.preference import DashboardLayoutRecord, UserPreference


def _utc_now_seconds() -> int:
    return int(datetime.now(UTC).timestamp())


class PreferenceRepository:
    """Read and write profile-owned preference rows without crossing profiles."""

    def get(self, session: Session, profile_id: str, key: str) -> UserPreference | None:
        """Return one preference row for the requested profile."""
        return session.scalar(
            select(UserPreference).where(
                UserPreference.profile_id == profile_id,
                UserPreference.key == key,
            )
        )

    def list_for_profile(self, session: Session, profile_id: str) -> list[UserPreference]:
        """Return every stored preference for one explicit profile."""
        return list(
            session.scalars(
                select(UserPreference)
                .where(UserPreference.profile_id == profile_id)
                .order_by(UserPreference.key)
            )
        )

    def upsert(
        self, session: Session, profile_id: str, key: str, value_json: str
    ) -> UserPreference:
        """Insert or replace one preference value inside the owning profile."""
        row = self.get(session, profile_id, key)
        now = _utc_now_seconds()
        if row is None:
            row = UserPreference(
                profile_id=profile_id,
                key=key,
                value_json=value_json,
                updated_at_utc=now,
            )
            session.add(row)
            return row
        row.value_json = value_json
        row.updated_at_utc = now
        return row

    def delete_keys(self, session: Session, profile_id: str, keys: tuple[str, ...]) -> None:
        """Remove selected keys so the next load falls back to defaults."""
        for key in keys:
            row = self.get(session, profile_id, key)
            if row is not None:
                session.delete(row)

    def get_default_layout(self, session: Session, profile_id: str) -> DashboardLayoutRecord | None:
        """Return the default named dashboard layout for one profile."""
        return session.scalar(
            select(DashboardLayoutRecord).where(
                DashboardLayoutRecord.profile_id == profile_id,
                DashboardLayoutRecord.is_default.is_(True),
            )
        )

    def upsert_default_layout(
        self,
        session: Session,
        profile_id: str,
        layout_json: str,
        *,
        name: str = "default",
    ) -> DashboardLayoutRecord:
        """Store the default dashboard layout JSON for one profile."""
        row = session.scalar(
            select(DashboardLayoutRecord).where(
                DashboardLayoutRecord.profile_id == profile_id,
                DashboardLayoutRecord.name == name,
            )
        )
        now = _utc_now_seconds()
        if row is None:
            row = DashboardLayoutRecord(
                profile_id=profile_id,
                name=name,
                layout_json=layout_json,
                is_default=True,
                created_at_utc=now,
                updated_at_utc=now,
            )
            session.add(row)
            return row
        row.layout_json = layout_json
        row.is_default = True
        row.updated_at_utc = now
        return row
