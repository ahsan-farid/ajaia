"""Database engine and session plumbing (Postgres only)."""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

_settings = get_settings()

# pool_pre_ping matters here: Railway's TCP proxy drops idle connections, and
# without it the first request after a quiet period fails with a stale socket.
engine = create_engine(
    _settings.database_url,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=5,
    pool_recycle=280,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a session that is always closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create tables if they do not exist.

    Deliberately no Alembic: this project has three tables and a fixed schema, so
    a migration framework would be ceremony without payoff. See ARCHITECTURE.md.
    """
    from app import models  # noqa: F401  (import registers the mappers)

    models.Base.metadata.create_all(bind=engine)
