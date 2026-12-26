"""Atomic profile-scoped contact import policy integration tests."""

from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import Engine

from kara.application.contacts.import_export import (
    ContactImportError,
    ContactImportService,
    DuplicateChoice,
    DuplicatePolicy,
    MappedContactRow,
    suggest_contact_mapping,
    validate_contact_mapping,
)
from kara.application.contacts.service import ContactService
from kara.domain.contacts import ContactDraft
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.models.profile import Profile
from kara.infrastructure.database.repositories.profiles import ProfileRepository
from kara.infrastructure.import_export.contacts import read_contact_table


def _services_for(tmp_path: Path) -> tuple[Engine, ContactService, ContactImportService, str, str]:
    engine = create_database_engine(tmp_path / "contact-import.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    other_id = str(uuid4())
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
        session.add(Profile(id=other_id, name="Other", normalized_name="other"))
    return (engine, ContactService(sessions), ContactImportService(sessions), profile.id, other_id)


def _row(
    source_row: int, name: str, *, phone: str = "", category: str = "", tags: tuple[str, ...] = ()
) -> MappedContactRow:
    return MappedContactRow(
        source_row=source_row,
        draft=ContactDraft(
            first_name=name, mobile_number=phone or "09120000000", last_name="خانوادگی"
        ),
        category_name=category,
        tags=tags,
    )


def test_skip_update_and_import_all_are_profile_scoped(tmp_path: Path) -> None:
    engine, contacts, importer, profile_id, other_id = _services_for(tmp_path)
    try:
        original = contacts.create(
            profile_id,
            ContactDraft(
                first_name="Before", mobile_number="+1 202 555 0140", last_name="خانوادگی"
            ),
        )
        contacts.create(
            other_id,
            ContactDraft(
                first_name="Hidden", mobile_number="+1 202 555 0140", last_name="خانوادگی"
            ),
        )
        rows = (
            _row(2, "Updated", phone="+1 (202) 555-0140"),
            _row(3, "New", category="مشتریان", tags=("VIP",)),
        )
        skipped = importer.import_contacts(profile_id, rows, policy=DuplicatePolicy.SKIP)
        assert skipped.skipped_duplicates == 1
        assert skipped.created == 1
        assert skipped.categories_created == 1
        assert contacts.get(profile_id, original.id).first_name == "Before"
        updated = importer.import_contacts(profile_id, rows[:1], policy=DuplicatePolicy.UPDATE)
        assert updated.updated == 1
        assert updated.created == 0
        assert contacts.get(profile_id, original.id).first_name == "Updated"
        all_imported = importer.import_contacts(
            profile_id, rows[:1], policy=DuplicatePolicy.IMPORT_ALL
        )
        assert all_imported.created == 1
        assert all_imported.updated == 0
        assert contacts.count(profile_id) == 3
        assert contacts.count(other_id) == 1
    finally:
        engine.dispose()


def test_ask_each_requires_and_applies_decisions(tmp_path: Path) -> None:
    engine, contacts, importer, profile_id, _other_id = _services_for(tmp_path)
    try:
        existing = contacts.create(
            profile_id,
            ContactDraft(
                first_name="Existing",
                email="existing@example.test",
                last_name="خانوادگی",
                mobile_number="09120000000",
            ),
        )
        duplicate = _row(2, "Changed", phone="", tags=("reviewed",))
        duplicate = MappedContactRow(
            source_row=duplicate.source_row,
            draft=ContactDraft(
                first_name="Changed",
                email="existing@example.test",
                last_name="خانوادگی",
                mobile_number="09120000000",
            ),
            tags=duplicate.tags,
        )
        with pytest.raises(ContactImportError, match="every duplicate row"):
            importer.import_contacts(profile_id, [duplicate], policy=DuplicatePolicy.ASK_EACH)
        assert contacts.count(profile_id) == 1
        report = importer.import_contacts(
            profile_id,
            [duplicate],
            policy=DuplicatePolicy.ASK_EACH,
            decisions={2: DuplicateChoice.UPDATE},
        )
        assert report.updated == 1
        stored = contacts.get(profile_id, existing.id)
        assert stored is not None
        assert stored.first_name == "Changed"
        assert [tag.name for tag in contacts.list_contact_tags(profile_id, existing.id)] == [
            "reviewed"
        ]
    finally:
        engine.dispose()


def test_ambiguous_update_is_skipped_not_merged(tmp_path: Path) -> None:
    engine, contacts, importer, profile_id, _other_id = _services_for(tmp_path)
    try:
        for name in ("One", "Two"):
            contacts.create(
                profile_id,
                ContactDraft(
                    first_name=name, mobile_number="+1 202 555 0140", last_name="خانوادگی"
                ),
            )
        report = importer.import_contacts(
            profile_id,
            [_row(2, "Candidate", phone="+1 202 555 0140")],
            policy=DuplicatePolicy.UPDATE,
        )
        assert report.ambiguous_duplicates == 1
        assert report.imported == 0
        assert contacts.count(profile_id) == 2
    finally:
        engine.dispose()


def test_cancelled_import_rolls_back_all_staged_rows(tmp_path: Path) -> None:
    engine, contacts, importer, profile_id, _other_id = _services_for(tmp_path)
    calls = 0

    def cancel_after_first_staged_write() -> bool:
        nonlocal calls
        calls += 1
        return calls >= 4

    try:
        with pytest.raises(ContactImportError, match="cancelled before commit"):
            importer.import_contacts(
                profile_id,
                [_row(2, "First"), _row(3, "Second")],
                policy=DuplicatePolicy.IMPORT_ALL,
                cancelled=cancel_after_first_staged_write,
            )
        assert contacts.count(profile_id) == 0
    finally:
        engine.dispose()


def test_invalid_tag_rolls_back_contact_and_category(tmp_path: Path) -> None:
    engine, contacts, importer, profile_id, _other_id = _services_for(tmp_path)
    try:
        with pytest.raises(ValueError, match="Tag names"):
            importer.import_contacts(
                profile_id,
                [_row(2, "Invalid", category="Temporary", tags=("x" * 101,))],
                policy=DuplicatePolicy.IMPORT_ALL,
            )
        assert contacts.count(profile_id) == 0
        assert contacts.list_categories(profile_id) == []
    finally:
        engine.dispose()


def test_update_from_partial_mapping_preserves_unmapped_values_and_tags(tmp_path: Path) -> None:
    engine, contacts, importer, profile_id, _other_id = _services_for(tmp_path)
    category = contacts.create_category(profile_id, "Clients")
    existing = contacts.save_contact(
        profile_id,
        ContactDraft(
            first_name="Before",
            last_name="Smith",
            mobile_number="+1 202 555 0140",
            email="match@example.test",
            category_id=category.id,
        ),
        tags=["VIP"],
    )
    assert existing is not None
    row = MappedContactRow(
        source_row=2,
        draft=ContactDraft(
            first_name="After",
            email="match@example.test",
            last_name="خانوادگی",
            mobile_number="09120000000",
        ),
        mapped_fields=frozenset({"first_name", "email"}),
    )
    try:
        report = importer.import_contacts(profile_id, [row], policy=DuplicatePolicy.UPDATE)
        assert report.updated == 1
        updated = contacts.get(profile_id, existing.id)
        assert updated is not None
        assert updated.first_name == "After"
        assert updated.last_name == "Smith"
        assert updated.mobile_number == "+1 202 555 0140"
        assert updated.category_id == category.id
        assert [tag.name for tag in contacts.list_contact_tags(profile_id, existing.id)] == ["VIP"]
    finally:
        engine.dispose()


def test_import_one_thousand_valid_rows_atomically(tmp_path: Path) -> None:
    engine, contacts, importer, profile_id, _other_id = _services_for(tmp_path)
    source = tmp_path / "thousand-contacts.csv"
    records = ["first name,last name,mobile,email"]
    records.extend(
        f"Contact {index:04d},Family,0912{index:07d},contact{index:04d}@example.test"
        for index in range(1000)
    )
    source.write_text("\n".join(records) + "\n", encoding="utf-8")
    try:
        preview = read_contact_table(source)
        mapping = suggest_contact_mapping(preview.columns)
        validation = validate_contact_mapping(preview, mapping)
        assert len(validation.valid_rows) == 1000
        assert validation.issues == ()
        assert importer.find_duplicates(profile_id, validation.valid_rows) == ()
        report = importer.import_contacts(
            profile_id, validation.valid_rows, policy=DuplicatePolicy.SKIP
        )
        assert report.created == 1000
        assert report.skipped_duplicates == 0
        assert contacts.count(profile_id) == 1000
    finally:
        engine.dispose()


def test_import_report_carries_source_validation_issues(tmp_path: Path) -> None:
    from kara.application.contacts.import_export import ImportValidationIssue

    engine, contacts, importer, profile_id, _other_id = _services_for(tmp_path)
    issue = ImportValidationIssue(3, "Email must contain one non-empty local and domain part.")
    try:
        report = importer.import_contacts(
            profile_id, [_row(2, "Valid")], policy=DuplicatePolicy.IMPORT_ALL, invalid_rows=[issue]
        )
        assert report.created == 1
        assert report.invalid_rows == (issue,)
    finally:
        engine.dispose()
