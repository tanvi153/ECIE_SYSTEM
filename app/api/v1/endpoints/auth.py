"""
Authentication & Account REST API Endpoints (`/api/v1/auth`).
"""

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.v1.deps import AuthContext, get_app_settings, get_auth_context, get_db
from app.controllers import auth_controller
from app.core.config import Settings
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    SessionInfo,
    UserProfileResponse,
)
from app.schemas.common import ErrorResponse, MessageResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=LoginResponse,
    status_code=201,
    responses={409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Self-service customer registration (role is always CUSTOMER)",
)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> LoginResponse:
    return auth_controller.register_controller(payload, request, response, db, settings)


@router.post(
    "/login",
    response_model=LoginResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="Merchant / admin login",
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> LoginResponse:
    return auth_controller.login_controller(payload, request, response, db, settings)


@router.post(
    "/logout",
    response_model=MessageResponse,
    responses={401: {"model": ErrorResponse}},
    summary="Revoke current session and clear cookie",
)
def logout(
    response: Response,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> MessageResponse:
    return auth_controller.logout_controller(response, auth, db, settings)


@router.get(
    "/me",
    response_model=UserProfileResponse,
    responses={401: {"model": ErrorResponse}},
    summary="Get authenticated merchant profile",
)
def get_me(auth: AuthContext = Depends(get_auth_context)) -> UserProfileResponse:
    return auth_controller.serialize_user(auth.account)


@router.post(
    "/change-password",
    response_model=MessageResponse,
    responses={401: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Change password and revoke other active sessions",
)
def change_password(
    payload: ChangePasswordRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> MessageResponse:
    return auth_controller.change_password_controller(payload, auth, db)


@router.get(
    "/sessions",
    response_model=List[SessionInfo],
    responses={401: {"model": ErrorResponse}},
    summary="List recent sessions for current account",
)
def list_sessions(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> List[SessionInfo]:
    return auth_controller.list_sessions_controller(auth, db)


@router.delete(
    "/sessions/{session_id}",
    response_model=MessageResponse,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Revoke a specific session owned by the current account",
)
def revoke_session(
    session_id: UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> MessageResponse:
    return auth_controller.revoke_session_controller(session_id, auth, db)
