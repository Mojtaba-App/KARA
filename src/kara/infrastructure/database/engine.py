"""SQLite engine creation with per-connection safety and concurrency settings."""

from pathlib import Path

from sqlalchemy import URL, Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker


def create_database_engine(database_path: Path, *, echo: bool = False) -> Engine:
    """Create a SQLite engine and enable foreign keys and WAL for file databases."""
    path = Path(database_path)
    database_name = str(path) if str(path) == ":memory:" else str(path.resolve())
    if database_name != ":memory:":
        path = Path(database_name)
        path.parent.mkdir(parents=True, exist_ok=True)

    url = URL.create("sqlite+pysqlite", database=database_name)
    engine = create_engine(
        url,
        echo=echo,
        connect_args={"check_same_thread": False, "timeout": 5.0},
        pool_pre_ping=True,
    )

    @event.listens_for(engine, "connect")
    def configure_sqlite(dbapi_connection: object, _connection_record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            if database_name != ":memory:":
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA synchronous=NORMAL")
        finally:
            cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a session factory; callers own and close each session."""
    return sessionmaker(bind=engine, expire_on_commit=False, class_=Session)
