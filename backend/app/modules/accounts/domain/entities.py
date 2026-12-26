from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from app.modules.accounts.domain.errors import AccountValidationError

EmailType = Literal["password_recovery", "welcome", "sign_in_alert", "password_changed"]
SessionStatus = Literal["active", "revoked", "expired"]
RevocationReason = Literal["logout", "password_reset", "token_reuse"]
ResetTokenStatus = Literal["active", "used", "superseded", "expired"]

MAX_DIRECTORY_RESULTS = 20


@dataclass(frozen=True, slots=True)
class DirectoryUserEntry:
    id: UUID
    display_name: str
    username: str


@dataclass(frozen=True, slots=True)
class NormalizedDirectoryQuery:
    term: str
    username_only: bool
    like_pattern: str


def escape_like_literal(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def normalize_directory_query(raw: str) -> NormalizedDirectoryQuery | None:
    if "\x00" in raw:
        raise AccountValidationError({"q": ["Search query contains invalid characters."]})
    trimmed = raw.strip()
    if not trimmed:
        return None
    if trimmed.startswith("@"):
        username_only = True
        match_text = trimmed[1:]
    else:
        username_only = False
        match_text = trimmed
    if not match_text:
        return None
    term = match_text.lower()
    return NormalizedDirectoryQuery(
        term=term,
        username_only=username_only,
        like_pattern=f"%{escape_like_literal(term)}%",
    )


@dataclass(frozen=True, slots=True)
class UserAccount:
    id: UUID
    display_name: str
    username: str
    username_normalized: str
    email: str
    email_normalized: str
    password_hash: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class DeviceSession:
    id: UUID
    user_id: UUID
    refresh_token_hash: str
    previous_refresh_token_hash: str | None
    last_rotated_at: datetime | None
    created_at: datetime
    last_activity_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    revocation_reason: RevocationReason | None

    def status_at(self, now_utc: datetime) -> SessionStatus:
        if self.revoked_at is not None:
            return "revoked"
        if now_utc >= self.expires_at:
            return "expired"
        return "active"


@dataclass(frozen=True, slots=True)
class PasswordResetToken:
    id: UUID
    user_id: UUID
    token_hash: str
    issued_at: datetime
    expires_at: datetime
    used_at: datetime | None
    superseded_at: datetime | None

    def status_at(self, now_utc: datetime) -> ResetTokenStatus:
        if self.used_at is not None:
            return "used"
        if self.superseded_at is not None:
            return "superseded"
        if now_utc >= self.expires_at:
            return "expired"
        return "active"


@dataclass(frozen=True, slots=True)
class EmailMessage:
    to_email: str
    to_name: str
    subject: str
    text_content: str
    html_content: str
    email_type: EmailType
