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
    type: Literal["dm"]
    partner: DirectoryUserEntryResponse
    created_at: datetime
    last_message_at: datetime | None

    @classmethod
    def from_entity(cls, entity: ConversationSummary) -> ConversationSummaryResponse:
        return cls(
            id=entity.id,
            type=entity.type,
            partner=DirectoryUserEntryResponse.from_entity(entity.partner),
            created_at=entity.created_at,
            last_message_at=entity.last_message_at,
        )


class ConversationListResponse(BaseModel):
    items: list[ConversationSummaryResponse]


class OpenDmResponse(BaseModel):
    conversation: ConversationSummaryResponse
    created: bool

    @classmethod
    def from_result(cls, result: OpenDmResult) -> OpenDmResponse:
        return cls(
            conversation=ConversationSummaryResponse.from_entity(result.conversation),
            created=result.created,
        )
