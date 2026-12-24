"""
Authentication Controller.

Translates HTTP requests/cookies between API routes and `app.services.auth_service`.
"""

from typing import List
from uuid import UUID

from fastapi import Request, Response
from sqlalchemy.orm import Session

from app.api.v1.deps import AuthContext
from app.core.config import Settings
from app.core.roles import home_path_for_role
from app.db.models import Account
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    SessionInfo,
    UserProfileResponse,
)
from app.schemas.common import MessageResponse
from app.services import auth_service


def serialize_user(account: MerchantAccount) -> UserProfileResponse:
    store_name = account.store.store_name if account.store is not None else None
    return UserProfileResponse(
        id=account.id,
        username=account.username,
        email=account.email,
        full_name=account.full_name,
        role=account.role,  # type: ignore[arg-type]
        store_id=account.store_id,
        store_name=store_name,
        is_active=account.is_active,
        created_at=account.created_at,
        last_login_at=account.last_login_at,
    )


def register_controller(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session,
    settings: Settings,
) -> LoginResponse:
    account = auth_service.register_customer(
        db,
        full_name=payload.full_name,
        username=payload.username,
        email=payload.email,
        password=payload.password,
    )
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("User-Agent")
    raw_token, _ = auth_service.create_session(
        db,
        account=account,
        ttl_hours=settings.session_ttl_hours,
        user_agent=user_agent,
        ip_address=client_ip,
    )
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )
    return LoginResponse(
        user=serialize_user(account),
        redirect_to=home_path_for_role(account.role),
        message="Customer account created successfully.",
    )


def login_controller(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session,
    settings: Settings,
) -> LoginResponse:
    account = auth_service.authenticate_account(
        db,
        identifier=payload.identifier,
        password=payload.password,
    )
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("User-Agent")
    raw_token, _ = auth_service.create_session(
        db,
        account=account,
        ttl_hours=settings.session_ttl_hours,
        user_agent=user_agent,
        ip_address=client_ip,
    )
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )
    redirect_to = home_path_for_role(account.role)
    return LoginResponse(user=serialize_user(account), redirect_to=redirect_to)


def logout_controller(
    response: Response,
    auth: AuthContext,
    db: Session,
    settings: Settings,
) -> MessageResponse:
    auth_service.revoke_session(db, session_row=auth.session)
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    return MessageResponse(message="Logged out successfully.")


def change_password_controller(
    payload: ChangePasswordRequest,
    auth: AuthContext,
    db: Session,
) -> MessageResponse:
    auth_service.change_password(
        db,
        account=auth.account,
        current_password=payload.current_password,
        new_password=payload.new_password,
        current_session_id=auth.session.id,
    )
    return MessageResponse(message="Password updated and other active sessions revoked.")


def list_sessions_controller(auth: AuthContext, db: Session) -> List[SessionInfo]:
    sessions = auth_service.list_account_sessions(db, account=auth.account)
    return [
        SessionInfo(
            id=sess.id,
            created_at=sess.created_at,
            expires_at=sess.expires_at,
            revoked_at=sess.revoked_at,
            user_agent=sess.user_agent,
            ip_address=sess.ip_address,
            is_current=(sess.id == auth.session.id),
        )
        for sess in sessions
    ]


def revoke_session_controller(
    session_id: UUID,
    auth: AuthContext,
    db: Session,
) -> MessageResponse:
    auth_service.revoke_session_by_id(db, account=auth.account, session_id=session_id)
    return MessageResponse(message="Session revoked.")
