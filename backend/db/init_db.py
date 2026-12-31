from backend.db.database import Base, get_engine
from backend.db import models  # noqa: F401  (ensures models are registered on Base.metadata)


def init_db() -> None:
    """Create all database tables if they do not already exist."""
    active_engine = get_engine()
    Base.metadata.create_all(bind=active_engine)


if __name__ == "__main__":
    init_db()
    print("Database tables initialized successfully.")
