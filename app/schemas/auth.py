"""
Authentication & Account Pydantic v2 Schemas.
"""

from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

UserRoleLiteral = Literal["ADMIN", "MERCHANT", "CUSTOMER"]


class LoginRequest(BaseModel):
    identifier: str = Field(
        ...,
        min_length=2,
        max_length=255,
        description="Registered merchant username or email address.",
    )
    password: str = Field(..., min_length=1, max_length=72)

    @field_validator("identifier")
    @classmethod
    def _strip_identifier(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Identifier must be at least 2 characters.")
        return cleaned


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=72)
    new_password: str = Field(..., min_length=8, max_length=72)

    @field_validator("new_password")
    @classmethod
    def _validate_new_password(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must not exceed 72 UTF-8 bytes.")
        if value.strip() == "":
            raise ValueError("Password cannot be blank.")
        return value


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    full_name: str
    role: UserRoleLiteral
    store_id: Optional[int] = None
    store_name: Optional[str] = None
    is_active: bool
    created_at: datetime
    last_login_at: Optional[datetime] = None


class LoginResponse(BaseModel):
    user: UserProfileResponse
    redirect_to: str = Field(description="Role-appropriate landing route (/dashboard or /admin/overview).")
    message: str = "Login successful."


class SessionInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    expires_at: datetime
    revoked_at: Optional[datetime] = None
    user_agent: Optional[str] = None
    ip_address: Optional[str] = None
    is_current: bool = False
