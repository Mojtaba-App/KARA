"""Profile-owned preference persistence, recovery, and QSettings migration."""

from pathlib import Path

from PySide6.QtCore import QSettings
from sqlalchemy import select

from kara.application.contacts.service import ContactService
from kara.application.preferences.service import PreferenceService
from kara.application.profiles.service import ProfileService
from kara.domain.contacts import ContactDraft
from kara.domain.preferences import PreferenceValidationError
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.models.application_metadata import ApplicationMetadata
from kara.infrastructure.database.models.preference import UserPreference
from kara.infrastructure.database.repositories.profiles import ProfileRepository


def _services(tmp_path: Path):
    engine = create_database_engine(tmp_path / "preferences.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
    service = PreferenceService(sessions, recovery_dir=tmp_path / "recovery")
    return (engine, sessions, profile.id, service)


def test_preferences_are_isolated_between_profiles(tmp_path: Path) -> None:
    engine, sessions, first_id, preferences = _services(tmp_path)
    profiles = ProfileService(sessions)
    try:
        second = profiles.create("خانه")
        preferences.set_value(first_id, "appearance.theme", "dark")
        preferences.set_value(second.id, "appearance.theme", "light")
        assert preferences.load(first_id).theme == "dark"
        assert preferences.load(second.id).theme == "light"
    finally:
        engine.dispose()


def test_invalid_stored_preference_recovers_to_default_and_keeps_a_copy(tmp_path: Path) -> None:
    engine, sessions, profile_id, preferences = _services(tmp_path)
    try:
        with sessions.begin() as session:
            session.add(
                UserPreference(
                    profile_id=profile_id,
                    key="appearance.theme",
                    value_json='"ultraviolet"',
                    updated_at_utc=1,
                )
            )
        snapshot = preferences.load(profile_id)
        assert snapshot.theme == "system"
        with sessions() as session:
            recovery = session.scalar(
                select(ApplicationMetadata).where(
                    ApplicationMetadata.key == f"pref_recovery:{profile_id}:appearance.theme"
                )
            )
        assert recovery is not None
        assert "ultraviolet" in recovery.value_json
    finally:
        engine.dispose()


def test_invalid_import_is_rejected_and_written_to_recovery(tmp_path: Path) -> None:
    engine, _sessions, profile_id, preferences = _services(tmp_path)
    try:
        preferences.set_value(profile_id, "appearance.theme", "dark")
        try:
            preferences.import_json(profile_id, "{not-json")
        except PreferenceValidationError:
            pass
        else:
            raise AssertionError("Expected invalid settings import to be rejected.")
        assert preferences.load(profile_id).theme == "dark"
        recovered = list((tmp_path / "recovery").glob("invalid-preferences-*.json"))
        assert recovered
        assert recovered[0].read_text(encoding="utf-8") == "{not-json"
    finally:
        engine.dispose()


def test_settings_export_is_atomic_and_import_rejects_oversized_files(tmp_path: Path) -> None:
    engine, _sessions, profile_id, preferences = _services(tmp_path)
    destination = tmp_path / "kara-settings.json"
    destination.write_text("previous", encoding="utf-8")
    try:
        try:
            preferences.export_to_path(profile_id, destination, overwrite=False)
        except FileExistsError:
            pass
        else:
            raise AssertionError("Expected an existing settings export to require overwrite.")
        assert destination.read_text(encoding="utf-8") == "previous"
        preferences.export_to_path(profile_id, destination, overwrite=True)
        exported = destination.read_text(encoding="utf-8")
        assert '"schema_version"' in exported
        assert '"preferences"' in exported
        oversized = tmp_path / "huge.json"
        oversized.write_bytes(b"{" + b"a" * 1_048_576)
        try:
            preferences.import_from_path(profile_id, oversized)
        except PreferenceValidationError:
            pass
        else:
            raise AssertionError("Expected an oversized settings file to be rejected.")
    finally:
        engine.dispose()


def test_qsettings_migration_copies_legacy_theme_clock_and_layout(tmp_path: Path) -> None:
    engine, _sessions, profile_id, preferences = _services(tmp_path)
    settings = QSettings(str(tmp_path / "legacy.ini"), QSettings.Format.IniFormat)
    settings.setValue("appearance/theme", "dark")
    settings.setValue("dashboard/clock/use_24_hour", False)
    settings.setValue(
        "dashboard/layout",
        '{"order":["statistics","clock","quick_actions"],"visible":["statistics","clock"]}',
    )
    try:
        snapshot = preferences.migrate_qsettings(profile_id, settings)
        assert snapshot.theme == "dark"
        assert snapshot.clock_use_24_hour is False
        assert snapshot.dashboard_layout.order[0] == "statistics"
        assert settings.value("preferences/migrated_from_qsettings", False, type=bool) is True
    finally:
        engine.dispose()


def test_profile_switch_keeps_contact_search_and_export_isolated(tmp_path: Path) -> None:
    engine, sessions, first_id, preferences = _services(tmp_path)
    profiles = ProfileService(sessions)
    contacts = ContactService(sessions)
    try:
        second = profiles.create("کار")
        contacts.create(
            first_id, ContactDraft(first_name="Alpha", last_name="One", mobile_number="09120000000")
        )
        contacts.create(
            second.id, ContactDraft(first_name="Beta", last_name="Two", mobile_number="09120000000")
        )
        preferences.set_value(first_id, "contacts.page_size", 10)
        preferences.set_value(second.id, "contacts.page_size", 20)
        assert [item.first_name for item in contacts.list_contacts(first_id, query="Alpha")] == [
            "Alpha"
        ]
        assert contacts.list_contacts(second.id, query="Alpha") == []
        assert preferences.load(first_id).contacts_page_size == 10
        assert preferences.load(second.id).contacts_page_size == 20
        from kara.application.contacts.import_export import ContactExportService
        from kara.infrastructure.import_export.contacts import ContactFileFormat, read_contact_table

        export = ContactExportService(sessions)
        destination = tmp_path / "first.csv"
        export.export_contacts(first_id, destination, ContactFileFormat.CSV, ("first_name",))
        preview = read_contact_table(destination)
        names = {row[0] for row in preview.rows}
        assert names == {"Alpha"}
    finally:
        engine.dispose()
