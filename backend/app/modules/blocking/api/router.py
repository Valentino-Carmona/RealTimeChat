from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import (
    get_block_presence_notifier,
    get_realtime_broker,
)
from app.core.rate_limit import RateLimiter
from app.modules.accounts.api.dependencies import (
    get_current_user,
    get_db_session,
    get_rate_limiter,
)
from app.modules.accounts.domain.entities import UserAccount
from app.modules.blocking.api.schemas import (
    BlockedUsersListResponse,
    BlockUserResponse,
    UnblockUserResponse,
)
from app.modules.blocking.application.service import BlockingService
from app.modules.blocking.domain.ports import BlockPresenceNotifier
from app.modules.realtime.domain.ports import RealtimeBroker

blocking_router = APIRouter(prefix="/api/v1/blocks", tags=["blocking"])


@blocking_router.get(
    "",
    response_model=BlockedUsersListResponse,
    status_code=status.HTTP_200_OK,
)
async def list_blocked_users(
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> BlockedUsersListResponse:
    service = BlockingService(session=session, rate_limiter=rate_limiter)
    entries = await service.list_blocked_users(current_user_id=current_user.id)
    return BlockedUsersListResponse.from_entries(entries)


@blocking_router.put(
    "/{user_id}",
    response_model=BlockUserResponse,
    status_code=status.HTTP_200_OK,
)
async def block_user(
    user_id: str,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
    presence_notifier: Annotated[BlockPresenceNotifier, Depends(get_block_presence_notifier)],
) -> BlockUserResponse:
    service = BlockingService(
        session=session,
        rate_limiter=rate_limiter,
        realtime_broker=realtime_broker,
        presence_notifier=presence_notifier,
    )
    result = await service.block_user(
        current_user_id=current_user.id,
        raw_target_user_id=user_id,
    )
    return BlockUserResponse.from_result(result)


@blocking_router.delete(
    "/{user_id}",
    response_model=UnblockUserResponse,
    status_code=status.HTTP_200_OK,
)
async def unblock_user(
    user_id: str,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
    presence_notifier: Annotated[BlockPresenceNotifier, Depends(get_block_presence_notifier)],
) -> UnblockUserResponse:
    service = BlockingService(
        session=session,
        rate_limiter=rate_limiter,
        realtime_broker=realtime_broker,
        presence_notifier=presence_notifier,
    )
    result = await service.unblock_user(
        current_user_id=current_user.id,
        raw_target_user_id=user_id,
    )
    return UnblockUserResponse.from_result(result)
