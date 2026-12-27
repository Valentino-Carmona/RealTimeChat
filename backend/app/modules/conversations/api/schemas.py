from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.modules.accounts.api.schemas import DirectoryUserEntryResponse
from app.modules.conversations.domain.entities import ConversationSummary, OpenDmResult


class OpenDmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient_id: str


class ConversationSummaryResponse(BaseModel):
    id: UUID
    type: Literal["dm", "group"]
    title: str
    partner: DirectoryUserEntryResponse
    created_at: datetime
    last_message_at: datetime | None
    effective_activity_at: datetime
    last_message_preview: str | None
    last_message_sender_id: UUID | None
    unread_count: int
    first_unread_seq: int | None
    last_read_seq: int | None

    @classmethod
    def from_entity(cls, entity: ConversationSummary) -> ConversationSummaryResponse:
        return cls(
            id=entity.id,
            type=entity.type,
            title=entity.resolved_title,
            partner=DirectoryUserEntryResponse.from_entity(entity.partner),
            created_at=entity.created_at,
            last_message_at=entity.last_message_at,
            effective_activity_at=entity.resolved_effective_activity_at,
            last_message_preview=entity.last_message_preview,
            last_message_sender_id=entity.last_message_sender_id,
            unread_count=entity.unread_count,
            first_unread_seq=entity.first_unread_seq,
            last_read_seq=entity.last_read_seq,
        )


class ConversationListResponse(BaseModel):
    items: list[ConversationSummaryResponse]
    has_more: bool = False
    next_cursor: str | None = None


class OpenDmResponse(BaseModel):
    conversation: ConversationSummaryResponse
    created: bool

    @classmethod
    def from_result(cls, result: OpenDmResult) -> OpenDmResponse:
        return cls(
            conversation=ConversationSummaryResponse.from_entity(result.conversation),
            created=result.created,
        )
