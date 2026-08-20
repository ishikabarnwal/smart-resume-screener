import sqlite3
from collections.abc import Generator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from backend.config import get_settings
from backend.db.base import Base


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, connection_record) -> None:
    """SQLite ignores foreign keys unless they are switched on per connection."""
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def build_engine(database_url: str) -> Engine:
    """Create an engine configured for the given database URL.

    Tests use this too, so they exercise the same SQLite settings as the app.
    """
    connect_args = {}
    if database_url.startswith("sqlite"):
        # FastAPI serves requests from a threadpool, so a connection can be
        # handed to a different thread than the one that opened it.
        connect_args["check_same_thread"] = False

    return create_engine(database_url, connect_args=connect_args, future=True)


engine = build_engine(get_settings().database_url)

SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


def init_db() -> None:
    """Create any tables that do not exist yet."""
    # Imported here so the mappers are registered on Base.metadata before
    # create_all runs, without session.py importing models at module scope.
    import backend.models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a session and always closes it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
