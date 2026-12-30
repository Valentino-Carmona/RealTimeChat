from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import (
    get_realtime_broker,
    get_realtime_lifecycle_handler,
)
from app.core.rate_limit import RateLimiter
from app.modules.accounts.api.dependencies import (
    get_current_user,
    get_db_session,
)
from app.modules.accounts.domain.entities import UserAccount
from app.modules.messaging.api.schemas import (
    DeleteMessageResponse,
    EditMessageRequest,
    MessageDetailsResponse,
    MessageItemResponse,
    MessagePageResponse,
    MessageSearchResponse,
    SendMessageRequest,
)
from app.modules.messaging.application.service import MessagingService
from app.modules.realtime.domain.ports import RealtimeBroker, RealtimeLifecycleHandler

messaging_router = APIRouter(prefix="/api/v1/conversations", tags=["messaging"])


@messaging_router.get(
    "/{conversation_id}/messages",
    response_model=MessagePageResponse,
    status_code=status.HTTP_200_OK,
)
async def list_messages(
    conversation_id: str,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before: Annotated[str | None, Query()] = None,
) -> MessagePageResponse:
    service = MessagingService(session=session)
    page = await service.list_messages(
        current_user_id=current_user.id,
        raw_conversation_id=conversation_id,
        limit=limit,
        before=before,
    )
    return MessagePageResponse.from_page(page)


@messaging_router.post(
    "/{conversation_id}/messages",
    response_model=MessageItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def send_message(
    conversation_id: str,
    payload: SendMessageRequest,
    request: Request,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
    realtime_lifecycle_handler: Annotated[
        RealtimeLifecycleHandler, Depends(get_realtime_lifecycle_handler)
    ],
) -> MessageItemResponse:
    rate_limiter: RateLimiter = request.app.state.rate_limiter
    service = MessagingService(
        session=session,
        rate_limiter=rate_limiter,
        realtime_broker=realtime_broker,
        realtime_lifecycle_handler=realtime_lifecycle_handler,
    )
    record = await service.send_message(
        current_user_id=current_user.id,
        current_user_display_name=current_user.display_name,
        raw_conversation_id=conversation_id,
        raw_body=payload.body,
        quoted_message_id=payload.quoted_message_id,
    )
    return MessageItemResponse.from_entity(record)


@messaging_router.get(
    "/{conversation_id}/messages/search",
    response_model=MessageSearchResponse,
    status_code=status.HTTP_200_OK,
)
async def search_messages(
    conversation_id: str,
    request: Request,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    q: Annotated[str, Query()] = "",
) -> MessageSearchResponse:
    rate_limiter: RateLimiter = request.app.state.rate_limiter
    service = MessagingService(
        session=session,
        rate_limiter=rate_limiter,
    )
    result = await service.search_messages(
        current_user_id=current_user.id,
        raw_conversation_id=conversation_id,
        raw_query=q,
    )
    return MessageSearchResponse.from_result(result)


@messaging_router.patch(
    "/{conversation_id}/messages/{message_id}",
    response_model=MessageItemResponse,
    status_code=status.HTTP_200_OK,
)
async def edit_message(
    conversation_id: str,
    message_id: str,
    payload: EditMessageRequest,
    request: Request,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
) -> MessageItemResponse:
    rate_limiter: RateLimiter = request.app.state.rate_limiter
    service = MessagingService(
        session=session,
        rate_limiter=rate_limiter,
        realtime_broker=realtime_broker,
    )
    record = await service.edit_message(
        current_user_id=current_user.id,
        raw_conversation_id=conversation_id,
        raw_message_id=message_id,
        raw_body=payload.body,
    )
    return MessageItemResponse.from_entity(record)


@messaging_router.delete(
    "/{conversation_id}/messages/{message_id}",
    response_model=DeleteMessageResponse,
    status_code=status.HTTP_200_OK,
)
async def delete_message(
    conversation_id: str,
    message_id: str,
    request: Request,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
) -> DeleteMessageResponse:
    rate_limiter: RateLimiter = request.app.state.rate_limiter
    service = MessagingService(
        session=session,
        rate_limiter=rate_limiter,
        realtime_broker=realtime_broker,
    )
    outcome = await service.delete_message(
        current_user_id=current_user.id,
        raw_conversation_id=conversation_id,
        raw_message_id=message_id,
    )
    return DeleteMessageResponse.from_outcome(outcome)


@messaging_router.get(
    "/{conversation_id}/messages/{message_id}/details",
    response_model=MessageDetailsResponse,
    status_code=status.HTTP_200_OK,
)
async def get_group_message_details(
    conversation_id: str,
    message_id: str,
    request: Request,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> MessageDetailsResponse:
    rate_limiter: RateLimiter = request.app.state.rate_limiter
    service = MessagingService(
        session=session,
        rate_limiter=rate_limiter,
    )
    result = await service.get_group_message_details(
        current_user_id=current_user.id,
        raw_conversation_id=conversation_id,
        raw_message_id=message_id,
    )
    return MessageDetailsResponse.from_result(result)
