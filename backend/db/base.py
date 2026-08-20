from datetime import datetime, timezone

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Shared declarative base for every table in the app."""


def utcnow() -> datetime:
    """Timezone-aware default for created_at columns."""
    return datetime.now(timezone.utc)
