from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import RateLimiter
from app.modules.accounts.api.dependencies import (
    get_current_user,
    get_db_session,
    get_rate_limiter,
)
from app.modules.accounts.domain.entities import UserAccount
from app.modules.conversations.api.schemas import (
    ConversationListResponse,
    ConversationSummaryResponse,
    OpenDmRequest,
    OpenDmResponse,
)
from app.modules.conversations.application.service import ConversationsService
from app.modules.conversations.infrastructure.repository import (
    DEFAULT_SIDEBAR_PAGE_SIZE,
    MAX_VISIBLE_DMS_LIMIT,
)

conversations_router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


@conversations_router.get(
    "",
    response_model=ConversationListResponse,
    status_code=status.HTTP_200_OK,
)
async def list_conversations(
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=MAX_VISIBLE_DMS_LIMIT)] = DEFAULT_SIDEBAR_PAGE_SIZE,
    cursor: Annotated[str | None, Query()] = None,
) -> ConversationListResponse:
    service = ConversationsService(session=session)
    page = await service.list_visible_dms(
        current_user_id=current_user.id,
        limit=limit,
        cursor=cursor,
    )
    return ConversationListResponse(
        items=[ConversationSummaryResponse.from_entity(item) for item in page.items],
        has_more=page.has_more,
        next_cursor=page.next_cursor,
    )


@conversations_router.post(
    "/dm",
    response_model=OpenDmResponse,
    status_code=status.HTTP_201_CREATED,
)
async def open_or_create_dm(
    payload: OpenDmRequest,
    response: Response,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> OpenDmResponse:
    service = ConversationsService(session=session, rate_limiter=rate_limiter)
    result = await service.open_or_create_dm(
        current_user_id=current_user.id,
        raw_recipient_id=payload.recipient_id,
    )
    response.status_code = status.HTTP_201_CREATED if result.created else status.HTTP_200_OK
    return OpenDmResponse.from_result(result)


@conversations_router.get(
    "/{conversation_id}",
    response_model=ConversationSummaryResponse,
    status_code=status.HTTP_200_OK,
)
async def get_conversation(
    conversation_id: str,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ConversationSummaryResponse:
    service = ConversationsService(session=session)
    summary = await service.get_conversation(
        current_user_id=current_user.id,
        raw_conversation_id=conversation_id,
    )
    return ConversationSummaryResponse.from_entity(summary)
