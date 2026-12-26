"""Alembic environment; migrations run through the configured application engine."""

from alembic import context
from sqlalchemy import Connection

from kara.infrastructure.database.models import Base

config = context.config
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Offline SQL generation is intentionally unsupported until required."""
    raise RuntimeError("KARA migrations require the application's SQLite connection.")


def run_migrations_online() -> None:
    """Use the connection supplied by the application composition root."""
    connection = config.attributes.get("connection")
    if not isinstance(connection, Connection):
        raise RuntimeError("Run migrations through KARA's configured database engine.")

    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


run_migrations_online()
