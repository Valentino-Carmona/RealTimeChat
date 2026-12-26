from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.messaging.domain.entities import MessagePage, MessageRecord

MAX_MESSAGE_BODY_RAW_LENGTH = 8000


class SendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(max_length=MAX_MESSAGE_BODY_RAW_LENGTH)


class MessageItemResponse(BaseModel):
    id: UUID
    seq: int
    conversation_id: UUID
    sender_id: UUID
    sender_display_name: str
    body: str
    created_at: datetime

    @classmethod
    def from_entity(cls, entity: MessageRecord) -> MessageItemResponse:
        return cls(
            id=entity.id,
            seq=entity.seq,
            conversation_id=entity.conversation_id,
            sender_id=entity.sender_id,
            sender_display_name=entity.sender_display_name,
            body=entity.body,
            created_at=entity.created_at,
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
