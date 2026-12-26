"""Programmatic Alembic migration runner for the application's active database."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.util.exc import CommandError
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from kara.core.errors import DatabaseInitializationError


def default_alembic_config_path() -> Path:
    """Return the development source tree's Alembic configuration path."""
    project_root = Path(__file__).resolve().parents[4]
    return project_root / "alembic.ini"


def upgrade_database(engine: Engine, config_path: Path | None = None) -> None:
    """Apply all Alembic revisions to the supplied database connection."""
    alembic_path = config_path or default_alembic_config_path()
    if not alembic_path.is_file():
        raise DatabaseInitializationError("Alembic configuration is unavailable.")

    config = Config(str(alembic_path))
    try:
        with engine.connect() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
    except (CommandError, OSError, SQLAlchemyError) as exc:
        raise DatabaseInitializationError("Database migration failed safely.") from exc
