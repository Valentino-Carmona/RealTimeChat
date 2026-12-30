from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

DELETED_MESSAGE_PLACEHOLDER = "This message was deleted"

ReceiptStatus = Literal["sent", "delivered", "read"]

RECEIPT_STATUS_RANK: dict[ReceiptStatus, int] = {
    "sent": 0,
    "delivered": 1,
    "read": 2,
}


def max_receipt_status(current: ReceiptStatus, candidate: ReceiptStatus) -> ReceiptStatus:
    """Return the higher status in the monotonic lattice sent < delivered < read."""
    return candidate if RECEIPT_STATUS_RANK[candidate] > RECEIPT_STATUS_RANK[current] else current


@dataclass(frozen=True, slots=True)
class QuotedMessageRecord:
    id: UUID
    seq: int
    sender_id: UUID | None
    sender_display_name: str | None
    body_snippet: str | None
    is_deleted: bool | None
    is_visible_to_viewer: bool


@dataclass(frozen=True, slots=True)
class ReceiptTransition:
    conversation_id: UUID
    sender_id: UUID
    message_id: UUID
    seq: int
    receipt_status: ReceiptStatus


@dataclass(frozen=True, slots=True)
class MessageRecord:
    id: UUID
    seq: int
    conversation_id: UUID
    sender_id: UUID
    sender_display_name: str
    body: str
    created_at: datetime
    edited_at: datetime | None = None
    deleted_at: datetime | None = None
    quoted_message: QuotedMessageRecord | None = None
    kind: Literal["user_message", "system_notice"] = "user_message"
    system_notice_type: str | None = None
    receipt_status: ReceiptStatus | None = None

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None


@dataclass(frozen=True, slots=True)
class MessagePage:
    items: list[MessageRecord]
    has_more: bool
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class SendMessageOutcome:
    record: MessageRecord
    isolated_to_sender: bool = False


@dataclass(frozen=True, slots=True)
class EditMessageOutcome:
    record: MessageRecord
    changed: bool
    affected_reply_ids: tuple[UUID, ...]
    isolated_to_sender: bool
    latest_for_viewer_ids: frozenset[UUID]
    affected_reply_ids_by_viewer: dict[UUID, tuple[UUID, ...]] | None = None


@dataclass(frozen=True, slots=True)
class DeleteMessageOutcome:
    message_id: UUID
    seq: int
    conversation_id: UUID
    deleted_at: datetime
    affected_reply_ids: tuple[UUID, ...]
    isolated_to_sender: bool
    latest_for_viewer_ids: frozenset[UUID]
    affected_reply_ids_by_viewer: dict[UUID, tuple[UUID, ...]] | None = None


@dataclass(frozen=True, slots=True)
class MessageSearchMatch:
    id: UUID
    seq: int
    created_at: datetime


@dataclass(frozen=True, slots=True)
class MessageSearchResult:
    query: str
    total_matches: int
    matches: list[MessageSearchMatch]
    truncated: bool


@dataclass(frozen=True, slots=True)
class MessageReaderEntry:
    user_id: UUID
    display_name: str
    username: str
    read_at: datetime


@dataclass(frozen=True, slots=True)
class MessageUnreadMemberEntry:
    user_id: UUID
    display_name: str
    username: str


@dataclass(frozen=True, slots=True)
class MessageDetailsResult:
    message_id: UUID
    conversation_id: UUID
    receipt_status: ReceiptStatus
    read_by: list[MessageReaderEntry]
    unread_by: list[MessageUnreadMemberEntry]
