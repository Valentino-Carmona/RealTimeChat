from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounts.api.dependencies import get_db_session
from app.modules.conversations.infrastructure.models import ConversationModel
from app.modules.messaging.domain.validators import validate_message_body
from app.modules.messaging.infrastructure.models import MessageModel

test_messaging_router = APIRouter(prefix="/api/v1/__test__", tags=["test-only"])


class SeedMessageItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sender_id: UUID
    body: str
    created_at: datetime


class SeedMessagesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: UUID
    messages: list[SeedMessageItem] = Field(min_length=1)


class SeedMessagesResponse(BaseModel):
    inserted_count: int


@test_messaging_router.post(
    "/seed-messages",
    response_model=SeedMessagesResponse,
    status_code=status.HTTP_201_CREATED,
)
async def seed_messages(
    payload: SeedMessagesRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SeedMessagesResponse:
    max_created_at: datetime | None = None
    for item in payload.messages:
        body = validate_message_body(item.body)
        created_at = (
            item.created_at.replace(tzinfo=UTC)
            if item.created_at.tzinfo is None
            else item.created_at.astimezone(UTC)
        )
        session.add(
            MessageModel(
                conversation_id=payload.conversation_id,
                sender_id=item.sender_id,
                body=body,
                created_at=created_at,
            )
        )
        await session.flush()
        if max_created_at is None or created_at > max_created_at:
            max_created_at = created_at

    if max_created_at is not None:
        await session.execute(
            update(ConversationModel)
            .where(ConversationModel.id == payload.conversation_id)
            .values(
                last_message_at=func.greatest(
                    func.coalesce(ConversationModel.last_message_at, max_created_at),
                    max_created_at,
                    ConversationModel.created_at,
                )
            )
        )

    await session.commit()
    return SeedMessagesResponse(inserted_count=len(payload.messages))
