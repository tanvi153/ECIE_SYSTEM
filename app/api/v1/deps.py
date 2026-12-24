"""
Shared FastAPI Dependencies for API v1.

Authentication and RBAC dependencies will be added here in Phase 5.
"""

from typing import Generator

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db as _get_db


def get_app_settings(request: Request) -> Settings:
    """Returns settings bound to the running FastAPI app instance."""
    return getattr(request.app.state, "settings", None) or get_settings()


def get_db() -> Generator[Session, None, None]:
    """Yields a transactional SQLAlchemy Session from the shared pool."""
    yield from _get_db()
