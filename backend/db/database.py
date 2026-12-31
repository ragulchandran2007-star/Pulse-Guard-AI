from collections.abc import Generator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.core.config import settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def normalize_database_url(url: str) -> str:
    """Normalize standard PostgreSQL URLs to use the installed psycopg v3 driver."""
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def _build_engine() -> Engine | None:
    if not settings.DATABASE_URL:
        return None
    normalized_url = normalize_database_url(settings.DATABASE_URL)
    return create_engine(
        normalized_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
    )


engine: Engine | None = _build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False)


def get_engine() -> Engine:
    """Return the active SQLAlchemy engine or raise a clear setup error."""
    if engine is None:
        raise RuntimeError(
            "DATABASE_URL is not configured. Copy .env.example to .env and set "
            "DATABASE_URL to your PostgreSQL connection string."
        )
    return engine


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that provides a database session per request."""
    active_engine = get_engine()
    SessionLocal.configure(bind=active_engine)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
