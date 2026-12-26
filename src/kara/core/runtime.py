"""Application composition root for Phase 1 infrastructure."""

import logging
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from kara.core.config import AppConfig, ConfigManager
from kara.core.errors import DatabaseInitializationError
from kara.core.paths import AppPaths
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.repositories.notes import NoteRepository
from kara.infrastructure.database.repositories.profiles import ProfileRepository
from kara.infrastructure.logging_setup import configure_logging


@dataclass(slots=True)
class Runtime:
    """Owned services created during startup and released during shutdown."""

    paths: AppPaths
    config: AppConfig
    engine: Engine
    session_factory: sessionmaker[Session]
    active_profile_id: str
    logger: logging.Logger
    database_path: Path

    def close(self) -> None:
        """Release all database connections owned by the runtime."""
        self.engine.dispose()

    def reopen(self) -> None:
        """Reconnect to the live database after a validated restore."""
        self.engine.dispose()
        self.engine = create_database_engine(self.database_path)
        self.session_factory = create_session_factory(self.engine)
        upgrade_database(self.engine)


def initialize_runtime(paths: AppPaths | None = None) -> Runtime:
    """Load safe configuration, logging, and a migrated SQLite database."""
    app_paths = paths or AppPaths.from_qt()
    app_paths.ensure_directories()

    load_result = ConfigManager(app_paths.config_file).load()
    logger = configure_logging(app_paths.log_dir, load_result.config.log_level)
    if load_result.warning:
        logger.warning("Configuration recovery: %s", load_result.warning)

    database_path = app_paths.data_dir / load_result.config.database_filename
    engine = create_database_engine(database_path)
    session_factory = create_session_factory(engine)
    try:
        upgrade_database(engine)
        with session_factory.begin() as session:
            profile = ProfileRepository.ensure_default_profile(session)
            NoteRepository().ensure_builtin_templates(session)
    except DatabaseInitializationError:
        engine.dispose()
        logger.error("Database startup failed; check storage availability and migration state.")
        raise
    except (SQLAlchemyError, ValueError, RuntimeError) as exc:
        engine.dispose()
        logger.error("Local profile initialization failed safely (%s).", type(exc).__name__)
        raise DatabaseInitializationError("Local profile initialization failed safely.") from exc

    return Runtime(
        paths=app_paths,
        config=load_result.config,
        engine=engine,
        session_factory=session_factory,
        active_profile_id=profile.id,
        logger=logger,
        database_path=database_path,
    )
