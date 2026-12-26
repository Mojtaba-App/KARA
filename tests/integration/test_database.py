"""SQLite connection setup and Alembic migration integration tests."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError

from kara.infrastructure.database.engine import (
    create_database_engine,
    create_session_factory,
)
from kara.infrastructure.database.migrations import (
    default_alembic_config_path,
    upgrade_database,
)
from kara.infrastructure.database.models import (
    ApplicationMetadata,
    Contact,
    ContactCategory,
    ContactTag,
    ContactTagRelation,
    Profile,
)


def test_database_initializes_migrates_and_enables_sqlite_pragmas(tmp_path: Path) -> None:
    database_path = tmp_path / "state" / "kara.sqlite3"
    engine = create_database_engine(database_path)
    try:
        upgrade_database(engine)
        upgrade_database(engine)

        table_names = inspect(engine).get_table_names()
        assert {
            "application_metadata",
            "alembic_version",
            "users",
            "contacts",
            "contact_categories",
            "contact_custom_fields",
            "contact_tags",
            "contact_tag_relations",
            "notes",
            "note_categories",
            "note_tags",
            "note_tag_relations",
            "note_templates",
            "note_recovery",
            "reminders",
            "activity_logs",
        }.issubset(table_names)
        with engine.connect() as connection:
            assert connection.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
            assert connection.execute(text("PRAGMA journal_mode")).scalar_one().lower() == "wal"

        sessions = create_session_factory(engine)
        with sessions.begin() as session:
            session.add(
                ApplicationMetadata(
                    key="foundation.test",
                    value_json='{"ready": true}',
                    updated_at_utc=1,
                )
            )
        with sessions() as session:
            stored = session.scalar(
                select(ApplicationMetadata).where(ApplicationMetadata.key == "foundation.test")
            )
            assert stored is not None
            assert stored.value_json == '{"ready": true}'
    finally:
        engine.dispose()


def test_profile_migration_preserves_existing_global_metadata(tmp_path: Path) -> None:
    engine = create_database_engine(tmp_path / "existing-database.sqlite3")
    try:
        config = Config(str(default_alembic_config_path()))
        with engine.connect() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "0001_application_metadata")

        sessions = create_session_factory(engine)
        with sessions.begin() as session:
            session.add(
                ApplicationMetadata(
                    key="migration.preservation",
                    value_json='{"preserve": true}',
                    updated_at_utc=1,
                )
            )

        upgrade_database(engine)
        with sessions() as session:
            stored = session.get(ApplicationMetadata, "migration.preservation")
            assert stored is not None
            assert stored.value_json == '{"preserve": true}'
            table_names = inspect(engine).get_table_names()
            assert "contacts" in table_names
            assert "notes" in table_names
            assert "reminders" in table_names
            assert "activity_logs" in table_names
    finally:
        engine.dispose()


def test_contact_relations_cannot_cross_profiles(tmp_path: Path) -> None:
    engine = create_database_engine(tmp_path / "profile-isolation.sqlite3")
    try:
        upgrade_database(engine)
        sessions = create_session_factory(engine)
        with sessions.begin() as session:
            session.add_all(
                [
                    Profile(id="profile-a", name="A", normalized_name="a"),
                    Profile(id="profile-b", name="B", normalized_name="b"),
                ]
            )
            session.flush()
            session.add_all(
                [
                    ContactCategory(
                        profile_id="profile-b",
                        name="Other profile",
                        normalized_name="other profile",
                    ),
                    ContactTag(
                        profile_id="profile-b",
                        name="Private",
                        normalized_name="private",
                    ),
                ]
            )
            session.flush()
            session.add(Contact(profile_id="profile-a", first_name="Alice"))

        with sessions() as session:
            category_id = session.scalar(
                select(ContactCategory.id).where(ContactCategory.profile_id == "profile-b")
            )
            tag_id = session.scalar(
                select(ContactTag.id).where(ContactTag.profile_id == "profile-b")
            )
            contact_id = session.scalar(select(Contact.id).where(Contact.profile_id == "profile-a"))
            assert category_id is not None
            assert tag_id is not None
            assert contact_id is not None
            session.add(Contact(profile_id="profile-a", first_name="Bob", category_id=category_id))
            with pytest.raises(IntegrityError):
                session.flush()
            session.rollback()

            session.add(
                ContactTagRelation(profile_id="profile-a", contact_id=contact_id, tag_id=tag_id)
            )
            with pytest.raises(IntegrityError):
                session.flush()
            session.rollback()
    finally:
        engine.dispose()


def test_in_memory_database_keeps_foreign_keys_enabled() -> None:
    engine = create_database_engine(Path(":memory:"))
    try:
        with engine.connect() as connection:
            assert connection.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
    finally:
        engine.dispose()
