"""Application-wide metadata persistence for non-secret installation settings."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from kara.infrastructure.database.models.application_metadata import ApplicationMetadata


def _utc_now_seconds() -> int:
    return int(datetime.now(UTC).timestamp())


class MetadataRepository:
    """Read and write global JSON metadata keys."""

    def get(self, session: Session, key: str) -> Any | None:
        """Return a decoded metadata value, or ``None`` when missing."""
        row = session.get(ApplicationMetadata, key)
        if row is None:
            return None
        try:
            return json.loads(row.value_json)
        except json.JSONDecodeError:
            return None

    def set(self, session: Session, key: str, value: Any) -> None:
        """Persist one JSON-serializable metadata value."""
        payload = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        row = session.get(ApplicationMetadata, key)
        now = _utc_now_seconds()
        if row is None:
            session.add(ApplicationMetadata(key=key, value_json=payload, updated_at_utc=now))
            return
        row.value_json = payload
        row.updated_at_utc = now
