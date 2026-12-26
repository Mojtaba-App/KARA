"""Validated preference persistence, import/export, reset, and QSettings migration."""

from __future__ import annotations

import json
import logging
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QSettings
from sqlalchemy.orm import Session, sessionmaker

from kara.domain.preferences import (
    DEFAULT_PREFERENCES,
    KNOWN_KEYS,
    SECTION_KEYS,
    DashboardLayoutPreference,
    PreferenceSet,
    PreferenceValidationError,
    dumps_preference,
    export_document,
    import_document,
    loads_preference,
    preference_set_from_mapping,
    validate_preference_value,
)
from kara.infrastructure.database.models.application_metadata import ApplicationMetadata
from kara.infrastructure.database.repositories.preferences import PreferenceRepository

_logger = logging.getLogger(__name__)
MAX_SETTINGS_EXPORT_BYTES = 1_048_576
_MIGRATION_FLAG = "preferences/migrated_from_qsettings"


class PreferenceService:
    """Load, validate, persist, and recover profile-owned preferences."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        repository: PreferenceRepository | None = None,
        recovery_dir: Path | None = None,
    ) -> None:
        self._sessions = sessions
        self._repository = repository or PreferenceRepository()
        self._recovery_dir = recovery_dir

    def load(self, profile_id: str) -> PreferenceSet:
        """Return a complete validated snapshot, recovering invalid stored values."""
        mapping = DEFAULT_PREFERENCES.to_mapping()
        with self._sessions.begin() as session:
            rows = self._repository.list_for_profile(session, profile_id)
            layout_row = self._repository.get_default_layout(session, profile_id)
            for row in rows:
                if row.key not in KNOWN_KEYS:
                    self._retain_invalid(session, profile_id, row.key, row.value_json)
                    continue
                try:
                    mapping[row.key] = validate_preference_value(
                        row.key, loads_preference(row.value_json)
                    )
                except PreferenceValidationError:
                    self._retain_invalid(session, profile_id, row.key, row.value_json)
                    mapping[row.key] = DEFAULT_PREFERENCES.to_mapping()[row.key]
                    self._repository.upsert(
                        session,
                        profile_id,
                        row.key,
                        dumps_preference(mapping[row.key]),
                    )
            if layout_row is not None:
                try:
                    mapping["dashboard.layout"] = validate_preference_value(
                        "dashboard.layout",
                        loads_preference(layout_row.layout_json),
                    )
                except PreferenceValidationError:
                    self._retain_invalid(
                        session, profile_id, "dashboard.layout", layout_row.layout_json
                    )
            return preference_set_from_mapping(mapping)

    def save_snapshot(self, profile_id: str, preferences: PreferenceSet) -> PreferenceSet:
        """Validate and persist a complete preference snapshot."""
        validated = preference_set_from_mapping(preferences.to_mapping())
        with self._sessions.begin() as session:
            for key, value in validated.to_mapping().items():
                self._repository.upsert(session, profile_id, key, dumps_preference(value))
            self._repository.upsert_default_layout(
                session,
                profile_id,
                dumps_preference(validated.dashboard_layout.to_json()),
            )
        return validated

    def set_value(self, profile_id: str, key: str, value: Any) -> PreferenceSet:
        """Validate and persist one preference key."""
        normalized = validate_preference_value(key, value)
        with self._sessions.begin() as session:
            self._repository.upsert(session, profile_id, key, dumps_preference(normalized))
            if key == "dashboard.layout":
                self._repository.upsert_default_layout(
                    session, profile_id, dumps_preference(normalized)
                )
        return self.load(profile_id)

    def reset_section(self, profile_id: str, section: str) -> PreferenceSet:
        """Restore one settings section to defaults."""
        keys = SECTION_KEYS.get(section)
        if keys is None:
            raise PreferenceValidationError("بخش تنظیمات ناشناخته است.")
        defaults = DEFAULT_PREFERENCES.to_mapping()
        with self._sessions.begin() as session:
            for key in keys:
                self._repository.upsert(session, profile_id, key, dumps_preference(defaults[key]))
            if section == "dashboard":
                self._repository.upsert_default_layout(
                    session,
                    profile_id,
                    dumps_preference(defaults["dashboard.layout"]),
                )
        return self.load(profile_id)

    def reset_all(self, profile_id: str) -> PreferenceSet:
        """Restore every preference for one profile to defaults."""
        return self.save_snapshot(profile_id, DEFAULT_PREFERENCES)

    def export_json(self, profile_id: str) -> str:
        """Return a validated JSON export of one profile's preferences."""
        document = export_document(self.load(profile_id))
        return json.dumps(document, ensure_ascii=False, indent=2)

    def export_to_path(self, profile_id: str, path: Path, *, overwrite: bool = False) -> None:
        """Write a validated settings export through a temporary file."""
        target = Path(path)
        if target.suffix.casefold() != ".json":
            raise PreferenceValidationError("پسوند فایل خروجی تنظیمات باید json باشد.")
        if not target.parent.is_dir():
            raise PreferenceValidationError("پوشه مقصد خروجی تنظیمات پیدا نشد.")
        if target.exists() and not overwrite:
            raise FileExistsError(target)
        raw = self.export_json(profile_id)
        encoded = raw.encode("utf-8")
        if len(encoded) > MAX_SETTINGS_EXPORT_BYTES:
            raise PreferenceValidationError("خروجی تنظیمات از سقف اندازه مجاز بیشتر است.")
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                prefix=f".{target.name}.",
                suffix=".tmp",
                dir=target.parent,
                delete=False,
            ) as temporary:
                temporary_path = Path(temporary.name)
                temporary.write(encoded)
                temporary.flush()
                os.fsync(temporary.fileno())
            if overwrite:
                os.replace(temporary_path, target)
            else:
                os.link(temporary_path, target)
                temporary_path.unlink()
            temporary_path = None
        except OSError as exc:
            raise PreferenceValidationError("خروجی تنظیمات ذخیره نشد.") from exc
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    def import_from_path(self, profile_id: str, path: Path) -> PreferenceSet:
        """Read a bounded settings file, then validate and apply it."""
        target = Path(path)
        try:
            size = target.stat().st_size
        except OSError as exc:
            raise PreferenceValidationError("فایل تنظیمات خوانده نشد.") from exc
        if size > MAX_SETTINGS_EXPORT_BYTES:
            raise PreferenceValidationError("فایل تنظیمات از سقف اندازه مجاز بیشتر است.")
        try:
            raw = target.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise PreferenceValidationError("فایل تنظیمات خوانده نشد.") from exc
        return self.import_json(profile_id, raw)

    def import_json(self, profile_id: str, raw: str) -> PreferenceSet:
        """Validate an imported document, then replace the profile snapshot."""
        try:
            document = json.loads(raw)
            preferences = import_document(document)
        except (json.JSONDecodeError, PreferenceValidationError) as exc:
            self._write_recovery_file(profile_id, raw)
            raise PreferenceValidationError("فایل تنظیمات نامعتبر است و اعمال نشد.") from exc
        return self.save_snapshot(profile_id, preferences)

    def migrate_qsettings(self, profile_id: str, settings: QSettings) -> PreferenceSet:
        """Copy pre-profile QSettings into the active profile once."""
        if settings.value(_MIGRATION_FLAG, False, type=bool):
            return self.load(profile_id)
        mapping = self.load(profile_id).to_mapping()
        theme = settings.value("appearance/theme")
        if isinstance(theme, str):
            try:
                mapping["appearance.theme"] = validate_preference_value("appearance.theme", theme)
            except PreferenceValidationError:
                pass
        layout_raw = settings.value("dashboard/layout")
        if isinstance(layout_raw, str):
            try:
                mapping["dashboard.layout"] = validate_preference_value(
                    "dashboard.layout", json.loads(layout_raw)
                )
            except (json.JSONDecodeError, PreferenceValidationError):
                pass
        mapping["clock.use_24_hour"] = _qsettings_bool(
            settings, "dashboard/clock/use_24_hour", True
        )
        mapping["clock.show_seconds"] = _qsettings_bool(
            settings, "dashboard/clock/show_seconds", False
        )
        mapping["clock.persian_numerals"] = _qsettings_bool(
            settings, "dashboard/clock/persian_numerals", True
        )
        stored_retention = settings.value("reminders/activity_retention_days")
        if stored_retention is not None:
            try:
                mapping["reminders.activity_retention_days"] = validate_preference_value(
                    "reminders.activity_retention_days", int(stored_retention)
                )
            except (TypeError, ValueError, PreferenceValidationError):
                pass
        snapshot = preference_set_from_mapping(mapping)
        self.save_snapshot(profile_id, snapshot)
        settings.setValue(_MIGRATION_FLAG, True)
        settings.sync()
        return snapshot

    def save_dashboard_layout(
        self, profile_id: str, layout: DashboardLayoutPreference
    ) -> PreferenceSet:
        """Persist a validated dashboard layout for one profile."""
        return self.set_value(profile_id, "dashboard.layout", layout.to_json())

    def _retain_invalid(self, session: Session, profile_id: str, key: str, raw: str) -> None:
        recovery_key = f"pref_recovery:{profile_id}:{key}"[:255]
        now = int(datetime.now(UTC).timestamp())
        row = session.get(ApplicationMetadata, recovery_key)
        payload = json.dumps({"raw": raw, "key": key}, ensure_ascii=True)
        if row is None:
            session.add(
                ApplicationMetadata(key=recovery_key, value_json=payload, updated_at_utc=now)
            )
        else:
            row.value_json = payload
            row.updated_at_utc = now
        _logger.warning("Recovered invalid preference %s for the active profile.", key)

    def _write_recovery_file(self, profile_id: str, raw: str) -> None:
        if self._recovery_dir is None:
            return
        self._recovery_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        path = self._recovery_dir / f"invalid-preferences-{profile_id}-{stamp}.json"
        path.write_text(raw, encoding="utf-8")


def _qsettings_bool(settings: QSettings, key: str, default: bool) -> bool:
    try:
        value = settings.value(key, default, type=bool)
    except (TypeError, ValueError):
        return default
    return value if isinstance(value, bool) else default
