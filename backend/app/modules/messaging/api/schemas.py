from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.messaging.domain.entities import (
    DELETED_MESSAGE_PLACEHOLDER,
    DeleteMessageOutcome,
    MessageDetailsResult,
    MessagePage,
    MessageReaderEntry,
    MessageRecord,
    MessageSearchMatch,
    MessageSearchResult,
    MessageUnreadMemberEntry,
    QuotedMessageRecord,
    ReceiptStatus,
)

MAX_MESSAGE_BODY_RAW_LENGTH = 8000


class SendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(max_length=MAX_MESSAGE_BODY_RAW_LENGTH)
    quoted_message_id: UUID | None = None


class EditMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(max_length=MAX_MESSAGE_BODY_RAW_LENGTH)


class QuotedMessageResponse(BaseModel):
    id: UUID
    seq: int
    sender_id: UUID | None
    sender_display_name: str | None
    body_snippet: str | None
    is_deleted: bool | None
    is_visible_to_viewer: bool

    @classmethod
    def from_entity(cls, entity: QuotedMessageRecord) -> QuotedMessageResponse:
        if not entity.is_visible_to_viewer:
            return cls(
                id=entity.id,
                seq=entity.seq,
                sender_id=None,
                sender_display_name=None,
                body_snippet=None,
                is_deleted=None,
                is_visible_to_viewer=False,
            )
        return cls(
            id=entity.id,
            seq=entity.seq,
            sender_id=entity.sender_id,
            sender_display_name=entity.sender_display_name,
            body_snippet=entity.body_snippet,
            is_deleted=entity.is_deleted,
            is_visible_to_viewer=entity.is_visible_to_viewer,
        )


class MessageItemResponse(BaseModel):
    id: UUID
    seq: int
    conversation_id: UUID
    kind: Literal["user_message", "system_notice"] = "user_message"
    system_notice_type: str | None = None
    sender_id: UUID
    sender_display_name: str
    body: str
    created_at: datetime
    edited_at: datetime | None = None
    is_deleted: bool = False
    deleted_at: datetime | None = None
    quoted_message: QuotedMessageResponse | None = None
    receipt_status: ReceiptStatus | None = None

    @classmethod
    def from_entity(cls, entity: MessageRecord) -> MessageItemResponse:
        return cls(
            id=entity.id,
            seq=entity.seq,
            conversation_id=entity.conversation_id,
            kind=entity.kind,
            system_notice_type=entity.system_notice_type,
            sender_id=entity.sender_id,
            sender_display_name=entity.sender_display_name,
            body=entity.body,
            created_at=entity.created_at,
            edited_at=entity.edited_at,
            is_deleted=entity.is_deleted,
            deleted_at=entity.deleted_at,
            quoted_message=(
                None
                if entity.quoted_message is None
                else QuotedMessageResponse.from_entity(entity.quoted_message)
            ),
            receipt_status=(
                None
                if entity.is_deleted or entity.kind == "system_notice"
                else entity.receipt_status
            ),
        )


class DeleteMessageResponse(BaseModel):
    id: UUID
    seq: int
    conversation_id: UUID
    body: str
    is_deleted: bool
    deleted_at: datetime

    @classmethod
    def from_outcome(cls, outcome: DeleteMessageOutcome) -> DeleteMessageResponse:
        return cls(
            id=outcome.message_id,
            seq=outcome.seq,
            conversation_id=outcome.conversation_id,
            body=DELETED_MESSAGE_PLACEHOLDER,
            is_deleted=True,
            deleted_at=outcome.deleted_at,
        )


class MessagePageResponse(BaseModel):
    items: list[MessageItemResponse]
    has_more: bool
    next_cursor: str | None

    @classmethod
    def from_page(cls, page: MessagePage) -> MessagePageResponse:
        return cls(
            items=[MessageItemResponse.from_entity(item) for item in page.items],
            has_more=page.has_more,
            next_cursor=page.next_cursor,
        )


class MessageSearchMatchResponse(BaseModel):
    id: UUID
    seq: int
    created_at: datetime

    @classmethod
    def from_entity(cls, entity: MessageSearchMatch) -> MessageSearchMatchResponse:
        return cls(
            id=entity.id,
            seq=entity.seq,
            created_at=entity.created_at,
        )


class MessageSearchResponse(BaseModel):
    query: str
    total_matches: int
    matches: list[MessageSearchMatchResponse]
    truncated: bool

    @classmethod
    def from_result(cls, result: MessageSearchResult) -> MessageSearchResponse:
        return cls(
            query=result.query,
            total_matches=result.total_matches,
            matches=[MessageSearchMatchResponse.from_entity(m) for m in result.matches],
            truncated=result.truncated,
        )


class MessageReaderResponse(BaseModel):
    user_id: UUID
    display_name: str
    username: str
    read_at: datetime

    @classmethod
    def from_entity(cls, entity: MessageReaderEntry) -> MessageReaderResponse:
        return cls(
            user_id=entity.user_id,
            display_name=entity.display_name,
            username=entity.username,
            read_at=entity.read_at,
        )


class MessageUnreadMemberResponse(BaseModel):
    user_id: UUID
    display_name: str
    username: str

    @classmethod
    def from_entity(cls, entity: MessageUnreadMemberEntry) -> MessageUnreadMemberResponse:
        return cls(
            user_id=entity.user_id,
            display_name=entity.display_name,
            username=entity.username,
        )


class MessageDetailsResponse(BaseModel):
    message_id: UUID
    conversation_id: UUID
    receipt_status: ReceiptStatus
    read_by: list[MessageReaderResponse]
    unread_by: list[MessageUnreadMemberResponse]

    @classmethod
    def from_result(cls, result: MessageDetailsResult) -> MessageDetailsResponse:
        return cls(
            message_id=result.message_id,
            conversation_id=result.conversation_id,
            receipt_status=result.receipt_status,
            read_by=[MessageReaderResponse.from_entity(entry) for entry in result.read_by],
            unread_by=[
                MessageUnreadMemberResponse.from_entity(entry) for entry in result.unread_by
            ],
        )
