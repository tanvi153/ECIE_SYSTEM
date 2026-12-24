"""
Shared FastAPI Dependencies for API v1 (Settings, DB Session, Auth, RBAC, Tenant Scope).
"""

from dataclasses import dataclass
from typing import Generator, Optional

from fastapi import Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.roles import UserRole, normalize_role
from app.db.models import Account, AuthSession
from app.db.session import get_db as _get_db
from app.services.auth_service import enforce_store_scope, resolve_session
from app.services.ml_registry import MLRegistry


@dataclass(frozen=True)
class AuthContext:
    """Authenticated principal and active server-side session."""

    account: MerchantAccount
    session: AuthSession


def get_app_settings(request: Request) -> Settings:
    """Returns settings bound to the running FastAPI app instance."""
    return getattr(request.app.state, "settings", None) or get_settings()


def get_db() -> Generator[Session, None, None]:
    """Yields a transactional SQLAlchemy Session from the shared pool."""
    yield from _get_db()


def get_ml_registry(request: Request) -> MLRegistry:
    """Returns the app-scoped MLRegistry holding loaded models & snapshots."""
    registry = getattr(request.app.state, "registry", None)
    if registry is None:
        settings = get_app_settings(request)
        registry = MLRegistry(settings)
        request.app.state.registry = registry
    return registry


def _extract_raw_token(request: Request, settings: Settings) -> Optional[str]:
    """Reads session token from explicit Authorization Bearer header or HttpOnly cookie."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip() or None
    cookie_token = request.cookies.get(settings.session_cookie_name)
    if cookie_token:
        return cookie_token.strip()
    return None


def get_auth_context(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
) -> AuthContext:
    """Validates cookie/Bearer session and returns AuthContext (401/403 on failure)."""
    raw_token = _extract_raw_token(request, settings)
    if not raw_token:
        raise UnauthorizedError("Authentication required.")
    account, session_row = resolve_session(db, raw_token=raw_token)
    return AuthContext(account=account, session=session_row)


def get_current_user(auth: AuthContext = Depends(get_auth_context)) -> MerchantAccount:
    """Returns the authenticated MerchantAccount."""
    return auth.account


def require_roles(*allowed_roles: UserRole):
    """Dependency factory enforcing canonical RBAC role membership."""
    allowed_values = {role.value for role in allowed_roles}

    def _checker(user: Account = Depends(get_current_user)) -> Account:
        if normalize_role(user.role) not in allowed_values:
            raise ForbiddenError("You do not have permission to access this resource.")
        return user

    return _checker


require_admin = require_roles(UserRole.ADMIN)
require_merchant = require_roles(UserRole.MERCHANT)
require_customer = require_roles(UserRole.CUSTOMER)


def resolve_store_scope(
    store_id: Optional[int] = Query(default=None, ge=1, description="Optional store_id (admins only; merchants are locked to their own store)."),
    user: MerchantAccount = Depends(get_current_user),
) -> Optional[int]:
    """Resolves the authorized store_id for tenant-scoped endpoints."""
    return enforce_store_scope(user, store_id)
