"""
Shared FastAPI Dependencies for API v1.

Database session, authentication, and RBAC dependencies will be added here
in Phases 4 and 5.
"""

from fastapi import Request

from app.core.config import Settings, get_settings


def get_app_settings(request: Request) -> Settings:
    """Returns settings bound to the running FastAPI app instance."""
    return getattr(request.app.state, "settings", None) or get_settings()
