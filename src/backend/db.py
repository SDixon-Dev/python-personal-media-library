# ==============================================================
# DB — SQLAlchemy engine/session setup and the get_db() dependency
# ==============================================================

"""Database connection setup - creates the SQLite engine, the session
factory routers use to talk to it, and the one-time table-creation helper.

This file has no film-specific knowledge; it's plumbing that models.py,
services/*.py, and routers/*.py all build on. If you're new to SQLAlchemy:
an "engine" is the actual connection to the .db file, a "session" is a
single conversation with the database (used for one request, then closed),
and `Base` is the shared parent class every table in models.py inherits from.
"""

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.config import settings

# Make sure the folder the .db file lives in actually exists before SQLite tries to open it.
settings.database_path.parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False},
)


@event.listens_for(engine, "connect")
def _enable_foreign_keys(dbapi_connection, _connection_record):
    """SQLite does not enforce foreign keys (and therefore ON DELETE CASCADE) unless told to per connection."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


# Every request gets its own Session from this factory (see get_db() below) -
# sessions are cheap to create and are NOT meant to be shared between requests.
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    """Every table class in models.py extends this. SQLAlchemy uses it to
    keep track of "every table that exists" so init_db() below can create
    them all in one go."""

    pass


def get_db() -> Iterator[Session]:
    """FastAPI dependency that yields a DB session and always closes it.

    Routers ask for a session by adding `db: Session = Depends(get_db)` to
    a route function's parameters - FastAPI calls this, hands the route the
    yielded session, and runs the `finally` block to close it once the
    request is done, even if the route raised an error.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all tables that don't already exist. Called once at app
    startup (see main.py) - safe to call every time the app starts, since
    it only creates tables that are missing rather than recreating everything."""
    from backend import models  # noqa: F401  (ensures models are registered on Base)

    Base.metadata.create_all(bind=engine)
