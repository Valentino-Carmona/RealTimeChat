from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class MessageRecord:
    id: UUID
    seq: int
    conversation_id: UUID
    sender_id: UUID
    sender_display_name: str
    body: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class MessagePage:
    items: list[MessageRecord]
    has_more: bool
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class SendMessageOutcome:
    record: MessageRecord
    isolated_to_sender: bool = False
