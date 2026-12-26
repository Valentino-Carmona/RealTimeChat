from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from app.modules.accounts.domain.entities import DirectoryUserEntry
from app.modules.conversations.domain.errors import (
    ConversationUnavailableError,
    SelfChatNotAllowedError,
)


@dataclass(frozen=True, slots=True)
class ConversationSummary:
    id: UUID
    type: Literal["dm"]
    partner: DirectoryUserEntry
    created_at: datetime
    last_message_at: datetime | None


@dataclass(frozen=True, slots=True)
class OpenDmResult:
    conversation: ConversationSummary
    created: bool


def canonical_dm_pair(user_a_id: UUID, user_b_id: UUID) -> tuple[UUID, UUID]:
    if user_a_id == user_b_id:
        raise SelfChatNotAllowedError()
    return (user_a_id, user_b_id) if user_a_id < user_b_id else (user_b_id, user_a_id)


def parse_identifier(raw_id: str) -> UUID:
    try:
        return UUID(raw_id.strip())
    except (ValueError, AttributeError) as exc:
        raise ConversationUnavailableError() from exc
