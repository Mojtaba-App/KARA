"""CSV/XLSX/TXT export integration tests for profile-owned contacts."""

from pathlib import Path

from sqlalchemy import Engine

from kara.application.contacts.import_export import ContactExportService
from kara.application.contacts.service import ContactService
from kara.domain.contacts import ContactDraft
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.repositories.contacts import ContactRepository
from kara.infrastructure.database.repositories.profiles import ProfileRepository
from kara.infrastructure.import_export.contacts import (
    ContactExportRow,
    ContactFileError,
    ContactFileFormat,
    export_contact_table,
    read_contact_table,
)


def _contacts_for(tmp_path: Path) -> tuple[Engine, ContactService, str]:
    engine = create_database_engine(tmp_path / "contact-export.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
    service = ContactService(sessions)
    service.create(
        profile.id,
        ContactDraft(
            first_name="سارا",
            last_name="احمدی",
            mobile_number="۰۹۱۲۱۲۳۴۵۶۷",
            email="sara@example.test",
            description="جلسه فردا",
        ),
    )
    return (engine, service, profile.id)


def test_contact_export_projection_preserves_persian_data(tmp_path: Path) -> None:
    engine, service, profile_id = _contacts_for(tmp_path)
    try:
        contact = service.list_contacts(profile_id)[0]
        columns = ("نام", "همراه", "ایمیل")
        row = ContactExportRow((contact.full_name, contact.mobile_number, contact.email))
        destination = tmp_path / "selected.csv"
        assert export_contact_table(destination, ContactFileFormat.CSV, columns, [row]) == 1
        raw = destination.read_bytes()
        assert raw.startswith(b"\xef\xbb\xbf")
        assert "سارا احمدی" in raw.decode("utf-8-sig")
        assert "۰۹۱۲۱۲۳۴۵۶۷" in raw.decode("utf-8-sig")
    finally:
        engine.dispose()


def test_export_service_supports_all_selected_filtered_and_category_scopes(tmp_path: Path) -> None:
    engine, contacts, profile_id = _contacts_for(tmp_path)
    sessions = create_session_factory(engine)
    exporter = ContactExportService(sessions)
    clients = contacts.create_category(profile_id, "Clients")
    internal = contacts.create_category(profile_id, "Internal")
    alpha = contacts.create(
        profile_id,
        ContactDraft(
            first_name="Alpha",
            category_id=clients.id,
            last_name="خانوادگی",
            mobile_number="09120000000",
        ),
    )
    beta = contacts.create(
        profile_id,
        ContactDraft(
            first_name="Beta",
            category_id=clients.id,
            last_name="خانوادگی",
            mobile_number="09120000000",
        ),
    )
    contacts.create(
        profile_id,
        ContactDraft(
            first_name="Gamma",
            category_id=internal.id,
            last_name="خانوادگی",
            mobile_number="09120000000",
        ),
    )
    try:
        columns = ("full_name", "category")
        all_path = tmp_path / "all.csv"
        all_report = exporter.export_contacts(profile_id, all_path, ContactFileFormat.CSV, columns)
        assert all_report.rows_written == 4
        all_preview = read_contact_table(all_path)
        assert {row[0] for row in all_preview.rows} == {
            "سارا احمدی",
            "Alpha خانوادگی",
            "Beta خانوادگی",
            "Gamma خانوادگی",
        }
        selected_path = tmp_path / "selected.txt"
        selected_report = exporter.export_contacts(
            profile_id,
            selected_path,
            ContactFileFormat.TXT,
            columns,
            contact_ids=(beta.id, alpha.id),
        )
        assert selected_report.rows_written == 2
        assert {row[0] for row in read_contact_table(selected_path).rows} == {
            "Alpha خانوادگی",
            "Beta خانوادگی",
        }
        filtered_path = tmp_path / "filtered.xlsx"
        filtered_report = exporter.export_contacts(
            profile_id,
            filtered_path,
            ContactFileFormat.XLSX,
            columns,
            query="Alp",
            category_id=clients.id,
        )
        assert filtered_report.rows_written == 1
        assert read_contact_table(filtered_path).rows == (("Alpha خانوادگی", "Clients"),)
        category_path = tmp_path / "category.csv"
        category_report = exporter.export_contacts(
            profile_id, category_path, ContactFileFormat.CSV, columns, category_id=internal.id
        )
        assert category_report.rows_written == 1
        assert read_contact_table(category_path).rows == (("Gamma خانوادگی", "Internal"),)
    finally:
        engine.dispose()


def test_export_streams_multiple_repository_pages(tmp_path: Path) -> None:
    engine = create_database_engine(tmp_path / "paged-contact-export.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
        repository = ContactRepository()
        for index in range(205):
            repository.create(
                session,
                profile.id,
                ContactDraft(
                    first_name=f"Contact {index:04d}",
                    last_name="خانوادگی",
                    mobile_number="09120000000",
                ),
            )
    destination = tmp_path / "paged.csv"
    try:
        report = ContactExportService(sessions).export_contacts(
            profile.id, destination, ContactFileFormat.CSV, ("full_name",)
        )
        preview = read_contact_table(destination)
        assert report.rows_written == 205
        assert len(preview.rows) == 205
        assert preview.rows[0] == ("Contact 0000 خانوادگی",)
        assert preview.rows[-1] == ("Contact 0204 خانوادگی",)
    finally:
        engine.dispose()


def test_cancelled_export_preserves_existing_destination_and_cleans_temp_file(
    tmp_path: Path,
) -> None:
    destination = tmp_path / "protected.csv"
    destination.write_text("existing data", encoding="utf-8")
    checks = 0

    def cancel_after_write() -> bool:
        nonlocal checks
        checks += 1
        return checks >= 2

    import pytest

    with pytest.raises(ContactFileError, match="cancelled"):
        export_contact_table(
            destination,
            ContactFileFormat.CSV,
            ("نام",),
            (ContactExportRow(("سارا",)),),
            overwrite=True,
            cancelled=cancel_after_write,
        )
    assert destination.read_text(encoding="utf-8") == "existing data"
    assert list(tmp_path.glob(".protected.csv.*.tmp")) == []
