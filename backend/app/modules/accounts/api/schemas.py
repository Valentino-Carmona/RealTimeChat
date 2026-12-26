from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.accounts.domain.entities import DirectoryUserEntry, UserAccount


class UserProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    display_name: str
    username: str
    email: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_entity(cls, user: UserAccount) -> UserProfile:
        return cls(
            id=user.id,
            display_name=user.display_name,
            username=user.username,
            email=user.email,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )


class AuthSessionResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = 900
    user: UserProfile


class RegisterRequest(BaseModel):
    display_name: str
    username: str
    email: str
    password: str


class LoginRequest(BaseModel):
    identifier: str
    password: str = Field(max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str | None = None


class PasswordRecoveryRequestPayload(BaseModel):
    email: str


class PasswordRecoveryValidatePayload(BaseModel):
    token: str


class PasswordRecoveryConfirmPayload(BaseModel):
    token: str
    new_password: str
    confirm_password: str


class UpdateDisplayNameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str


class MessageResponse(BaseModel):
    message: str


class RecoveryTokenValidResponse(BaseModel):
    valid: bool


class DirectoryUserEntryResponse(BaseModel):
    id: UUID
    display_name: str
    username: str

    @classmethod
    def from_entity(cls, entry: DirectoryUserEntry) -> DirectoryUserEntryResponse:
        return cls(
            id=entry.id,
            display_name=entry.display_name,
            username=entry.username,
        )


class DirectorySearchResponse(BaseModel):
    items: list[DirectoryUserEntryResponse]
