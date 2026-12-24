"""
Merchant Authentication & Revocable Session Service.

Pure business logic module (zero FastAPI/HTTP imports). Uses `bcrypt` password
hashing and stores only SHA-256 hashes of opaque session tokens.
"""

from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple
from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
)
from app.core.security import (
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)
from app.core.roles import UserRole, normalize_role
from app.db.models import Account, AuthSession


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def register_customer(
    db: Session,
    *,
    full_name: str,
    username: str,
    email: str,
    password: str,
) -> Account:
    """
    Creates a new CUSTOMER account (always forces role='CUSTOMER' and store_id=None).
    """
    norm_username = username.strip().lower()
    norm_email = email.strip().lower()

    existing = (
        db.query(Account)
        .filter(
            or_(
                Account.username == norm_username,
                Account.email == norm_email,
            )
        )
        .first()
    )
    if existing is not None:
        if existing.username == norm_username:
            raise ConflictError("An account with this username already exists.")
        raise ConflictError("An account with this email address already exists.")

    account = Account(
        full_name=full_name.strip(),
        username=norm_username,
        email=norm_email,
        password_hash=hash_password(password),
        role=UserRole.CUSTOMER.value,
        store_id=None,
        is_active=True,
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def authenticate_account(
    db: Session,
    *,
    identifier: str,
    password: str,
) -> MerchantAccount:
    """Authenticates a merchant/admin by username or email."""
    normalized = identifier.strip().lower()
    account = (
        db.query(Account)
        .filter(
            or_(
                Account.username == normalized,
                Account.email == normalized,
            )
        )
        .first()
    )
    if account is None or not verify_password(password, account.password_hash):
        raise UnauthorizedError("Invalid username/email or password.")
    if not account.is_active:
        raise ForbiddenError("This merchant account has been deactivated.")
    return account


def create_session(
    db: Session,
    *,
    account: MerchantAccount,
    ttl_hours: int = 24,
    user_agent: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> Tuple[str, AuthSession]:
    """Creates a revocable server-side session and returns `(raw_token, session_row)`."""
    now = datetime.now(timezone.utc)
    raw_token = generate_session_token()
    session_row = AuthSession(
        account_id=account.id,
        token_hash=hash_session_token(raw_token),
        created_at=now,
        expires_at=now + timedelta(hours=ttl_hours),
        user_agent=(user_agent or "")[:255] or None,
        ip_address=(ip_address or "")[:64] or None,
    )
    account.last_login_at = now
    db.add(session_row)
    db.commit()
    db.refresh(session_row)
    db.refresh(account)
    return raw_token, session_row


def resolve_session(
    db: Session,
    *,
    raw_token: str,
) -> Tuple[MerchantAccount, AuthSession]:
    """Validates an opaque session token and returns `(account, session_row)`."""
    if not raw_token:
        raise UnauthorizedError("Authentication required.")

    token_digest = hash_session_token(raw_token)
    session_row = db.query(AuthSession).filter(AuthSession.token_hash == token_digest).first()
    if session_row is None or session_row.revoked_at is not None:
        raise UnauthorizedError("Invalid or expired session.")

    if _ensure_utc(session_row.expires_at) <= datetime.now(timezone.utc):
        raise UnauthorizedError("Session has expired. Please log in again.")

    account = session_row.account
    if account is None or not account.is_active:
        raise ForbiddenError("Merchant account is inactive.")
    return account, session_row


def revoke_session(db: Session, *, session_row: AuthSession) -> None:
    """Marks the given session as revoked."""
    if session_row.revoked_at is None:
        session_row.revoked_at = datetime.now(timezone.utc)
        db.commit()


def revoke_session_by_id(
    db: Session,
    *,
    account: MerchantAccount,
    session_id: UUID,
) -> None:
    """Revokes a specific session belonging to the authenticated account."""
    target = (
        db.query(AuthSession)
        .filter(AuthSession.id == session_id, AuthSession.account_id == account.id)
        .first()
    )
    if target is None:
        raise NotFoundError("Session not found.")
    revoke_session(db, session_row=target)


def list_account_sessions(db: Session, *, account: MerchantAccount) -> List[AuthSession]:
    """Lists recent sessions for the authenticated account."""
    return (
        db.query(AuthSession)
        .filter(AuthSession.account_id == account.id)
        .order_by(AuthSession.created_at.desc())
        .limit(20)
        .all()
    )


def change_password(
    db: Session,
    *,
    account: MerchantAccount,
    current_password: str,
    new_password: str,
    current_session_id: Optional[UUID] = None,
) -> None:
    """Verifies current password, updates hash, and revokes other active sessions."""
    if not verify_password(current_password, account.password_hash):
        raise UnauthorizedError("Current password is incorrect.")
    if current_password == new_password:
        raise ConflictError("New password must differ from the current password.")

    account.password_hash = hash_password(new_password)
    now = datetime.now(timezone.utc)
    other_sessions = (
        db.query(AuthSession)
        .filter(
            AuthSession.account_id == account.id,
            AuthSession.revoked_at.is_(None),
        )
        .all()
    )
    for sess in other_sessions:
        if current_session_id is not None and sess.id == current_session_id:
            continue
        sess.revoked_at = now
    db.commit()


def enforce_store_scope(
    account: Account,
    requested_store_id: Optional[int] = None,
) -> Optional[int]:
    """
    Enforces strict server-side storefront isolation.

    - `ADMIN`: May pass any `requested_store_id`, or `None` for global scope.
    - `MERCHANT`: Locked to `account.store_id`. Requesting another store raises 403.
    - `CUSTOMER`: Never authorized for storefront-scoped analytics (403).
    """
    role = normalize_role(account.role)
    if role == UserRole.ADMIN.value:
        return requested_store_id
    if role != UserRole.MERCHANT.value:
        raise ForbiddenError("Merchant privileges are required for storefront analytics.")
    if account.store_id is None:
        raise ForbiddenError("No storefront is assigned to this merchant account.")
    if requested_store_id is not None and requested_store_id != account.store_id:
        raise ForbiddenError("You are not authorized to access another merchant's storefront.")
    return account.store_id
