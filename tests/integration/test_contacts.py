"""Profile-scoped contact workflows, duplicate policy, and recovery tests."""

from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import Engine

from kara.application.contacts.service import ContactService
from kara.domain.contacts import ContactDraft, CustomFieldDraft, DuplicateMatchRules
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.models.profile import Profile
from kara.infrastructure.database.repositories.profiles import ProfileRepository


def _service_for(tmp_path: Path) -> tuple[Engine, ContactService, str, str]:
    engine = create_database_engine(tmp_path / "contacts.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    other_id = str(uuid4())
    with sessions.begin() as session:
        default_profile = ProfileRepository.ensure_default_profile(session)
        session.add(Profile(id=other_id, name="Separate", normalized_name="separate"))
    return (engine, ContactService(sessions), default_profile.id, other_id)


def test_contact_crud_favorites_trash_and_profile_scope(tmp_path: Path) -> None:
    engine, service, owner_id, other_id = _service_for(tmp_path)
    try:
        created = service.create(
            owner_id,
            ContactDraft(
                first_name="Neda",
                last_name="Karimi",
                mobile_number="+۹۸ (۰۹۱۲) ۳۴۵-۶۷۸۹",
                organization="KARA",
            ),
        )
        hidden = service.create(
            other_id,
            ContactDraft(
                first_name="Other profile", last_name="خانوادگی", mobile_number="09120000000"
            ),
        )
        assert created.full_name == "Neda Karimi"
        assert created.mobile_number == "+۹۸ (۰۹۱۲) ۳۴۵-۶۷۸۹"
        assert created.mobile_normalized == "+9809123456789"
        assert service.count(owner_id) == 1
        assert service.count(other_id) == 1
        assert service.get(other_id, created.id) is None
        assert service.set_favorite(owner_id, created.id, True)
        assert service.count(owner_id, favorites_only=True) == 1
        assert service.record_view(owner_id, created.id)
        assert [item.id for item in service.recent_contacts(owner_id)] == [created.id]
        changed = service.update(
            owner_id,
            created.id,
            ContactDraft(
                first_name="Neda", last_name="Karimi", job_title="Lead", mobile_number="09120000000"
            ),
        )
        assert changed is not None
        assert changed.job_title == "Lead"
        assert service.soft_delete_many(owner_id, [created.id, created.id, hidden.id]) == 1
        assert service.get(owner_id, created.id) is None
        trashed = service.get(owner_id, created.id, include_deleted=True)
        assert trashed is not None
        assert trashed.deleted_at_utc is not None
        assert service.restore(owner_id, created.id)
        assert service.get(owner_id, created.id) is not None
    finally:
        engine.dispose()


def test_search_pagination_sort_and_favorite_filter_are_bounded(tmp_path: Path) -> None:
    engine, service, profile_id, _ = _service_for(tmp_path)
    try:
        service.create(
            profile_id,
            ContactDraft(
                first_name="Alpha",
                organization="One",
                description="100% service",
                last_name="خانوادگی",
                mobile_number="09120000000",
            ),
        )
        service.create(
            profile_id,
            ContactDraft(
                first_name="Beta",
                organization="Two",
                last_name="خانوادگی",
                mobile_number="09120000000",
            ),
        )
        assert [row.first_name for row in service.list_contacts(profile_id, query="100%")] == [
            "Alpha"
        ]
        assert service.list_contacts(profile_id, query="' OR 1=1 --") == []
        assert len(service.list_contacts(profile_id, sort_by="name", offset=1, limit=1)) == 1
        for index in range(53):
            service.create(
                profile_id,
                ContactDraft(
                    first_name=f"Person {index:03d}",
                    last_name="خانوادگی",
                    mobile_number="09120000000",
                ),
            )
        first_page = service.list_contacts(profile_id, sort_by="name", limit=50)
        second_page = service.list_contacts(profile_id, sort_by="name", offset=50, limit=50)
        assert len(first_page) == 50
        assert len(second_page) == 5
        assert {item.id for item in first_page}.isdisjoint(item.id for item in second_page)
        with pytest.raises(ValueError, match="Unsupported contact sort"):
            service.list_contacts(profile_id, sort_by="name; drop table contacts")
        with pytest.raises(ValueError, match="Pagination"):
            service.list_contacts(profile_id, limit=0)
    finally:
        engine.dispose()


def test_duplicate_candidates_explain_matches_without_merging(tmp_path: Path) -> None:
    engine, service, profile_id, other_id = _service_for(tmp_path)
    try:
        original = service.create(
            profile_id,
            ContactDraft(
                first_name="Sara",
                last_name="Ahmadi",
                organization="Example Org",
                mobile_number="+1 202 555 0140",
                email="sara@example.test",
            ),
        )
        service.create(
            other_id,
            ContactDraft(
                first_name="Sara",
                organization="Example Org",
                mobile_number="+1 202 555 0140",
                last_name="خانوادگی",
            ),
        )
        candidates = service.find_duplicate_candidates(
            profile_id,
            ContactDraft(
                first_name="SARA",
                last_name="AHMADI",
                organization=" example   org ",
                mobile_number="+1 (202) 555-0140",
                email="SARA@EXAMPLE.TEST",
            ),
        )
        assert len(candidates) == 1
        assert candidates[0].contact_id == original.id
        assert candidates[0].reasons == ("phone", "email", "name_organization")
        unchanged = service.get(profile_id, original.id)
        assert unchanged is not None
        assert unchanged.full_name == "Sara Ahmadi"
        assert (
            service.find_duplicate_candidates(
                profile_id,
                ContactDraft(
                    mobile_number="+1 202 555 0140", first_name="Different", last_name="خانوادگی"
                ),
                rules=DuplicateMatchRules(
                    match_phone=False, match_email=False, match_name_and_organization=False
                ),
            )
            == []
        )
    finally:
        engine.dispose()


def test_contact_fields_tags_and_custom_fields_save_atomically(tmp_path: Path) -> None:
    engine, service, profile_id, _ = _service_for(tmp_path)
    try:
        contact = service.save_contact(
            profile_id,
            ContactDraft(first_name="Before", last_name="خانوادگی", mobile_number="09120000000"),
            tags=["original"],
            custom_fields=[CustomFieldDraft("room", "Room", "4")],
        )
        assert contact is not None
        with pytest.raises(ValueError, match="unique per contact"):
            service.save_contact(
                profile_id,
                ContactDraft(first_name="After", last_name="خانوادگی", mobile_number="09120000000"),
                contact_id=contact.id,
                tags=["replacement"],
                custom_fields=[
                    CustomFieldDraft("room", "Room", "5"),
                    CustomFieldDraft(" ROOM ", "Other room", "6"),
                ],
            )
        stored = service.get(profile_id, contact.id)
        assert stored is not None
        assert stored.first_name == "Before"
        assert [tag.name for tag in service.list_contact_tags(profile_id, contact.id)] == [
            "original"
        ]
        assert service.list_custom_fields(profile_id, contact.id)[0].value == "4"
    finally:
        engine.dispose()


def test_categories_tags_and_custom_fields_are_profile_scoped(tmp_path: Path) -> None:
    engine, service, profile_id, other_id = _service_for(tmp_path)
    try:
        category = service.create_category(profile_id, "Clients", "#2563EB")
        with pytest.raises(ValueError, match="selected category"):
            service.create(
                other_id,
                ContactDraft(
                    first_name="No access",
                    category_id=category.id,
                    last_name="خانوادگی",
                    mobile_number="09120000000",
                ),
            )
        contact = service.create(
            profile_id,
            ContactDraft(
                first_name="Mina",
                category_id=category.id,
                last_name="خانوادگی",
                mobile_number="09120000000",
            ),
        )
        tags = service.set_tags(profile_id, contact.id, ["VIP", "vip", "Follow up"])
        assert [tag.normalized_name for tag in tags] == ["follow up", "vip"]
        assert [tag.id for tag in service.list_contact_tags(profile_id, contact.id)] == [
            tag.id for tag in tags
        ]
        vip_tag = next(tag for tag in tags if tag.normalized_name == "vip")
        assert service.delete_tag(profile_id, vip_tag.id)
        assert [tag.name for tag in service.list_contact_tags(profile_id, contact.id)] == [
            "Follow up"
        ]
        assert service.update_category(profile_id, category.id, "Customers", "#14B8A6") is not None
        with pytest.raises(ValueError, match="Reassign contacts"):
            service.delete_category(profile_id, category.id)
        field_draft = CustomFieldDraft("extension", "Extension", "۴۲")
        fields = service.set_custom_fields(profile_id, contact.id, [field_draft])
        assert len(fields) == 1
        assert fields[0].value == "۴۲"
        assert service.list_custom_fields(profile_id, contact.id)[0].field_key == "extension"
        with pytest.raises(ValueError, match="unique per contact"):
            service.set_custom_fields(
                profile_id,
                contact.id,
                [
                    CustomFieldDraft("Room", "Room", "4"),
                    CustomFieldDraft(" room ", "Alternate room", "5"),
                ],
            )
        assert (
            service.set_custom_fields(profile_id, contact.id, [field_draft])[0].field_key
            == "extension"
        )
    finally:
        engine.dispose()
