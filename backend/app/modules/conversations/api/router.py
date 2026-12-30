from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import (
    get_conversation_receipt_hook,
    get_realtime_broker,
)
from app.core.rate_limit import RateLimiter
from app.modules.accounts.api.dependencies import (
    get_current_user,
    get_db_session,
    get_rate_limiter,
)
from app.modules.accounts.domain.entities import UserAccount
from app.modules.conversations.api.schemas import (
    AddGroupMembersRequest,
    AddGroupMembersResponse,
    ClearConversationResponse,
    CombinedSearchResponse,
    ConversationListResponse,
    ConversationSummaryResponse,
    CreateGroupRequest,
    CreateGroupResponse,
    GroupDetailResponse,
    HideConversationResponse,
    LeaveGroupResponse,
    MarkReadRequest,
    MarkReadResponse,
    OpenDmRequest,
    OpenDmResponse,
    RemoveDepartedGroupResponse,
    RemoveGroupMemberResponse,
    UpdateGroupMemberRoleRequest,
    UpdateGroupMemberRoleResponse,
    UpdateGroupRequest,
    UpdateGroupResponse,
)
from app.modules.conversations.application.service import ConversationsService
from app.modules.conversations.domain.entities import SidebarFilter
from app.modules.conversations.domain.ports import ConversationReceiptHook
from app.modules.conversations.infrastructure.repository import (
    DEFAULT_SIDEBAR_PAGE_SIZE,
    MAX_VISIBLE_DMS_LIMIT,
)
from app.modules.realtime.domain.ports import RealtimeBroker

conversations_router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


@conversations_router.get(
    "",
    response_model=ConversationListResponse,
    status_code=status.HTTP_200_OK,
)
async def list_conversations(
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
    sidebar_filter: Annotated[SidebarFilter, Query(alias="filter")] = "all",
    limit: Annotated[int, Query(ge=1, le=MAX_VISIBLE_DMS_LIMIT)] = DEFAULT_SIDEBAR_PAGE_SIZE,
    cursor: Annotated[str | None, Query()] = None,
) -> ConversationListResponse:
    service = ConversationsService(session=session, realtime_broker=realtime_broker)
    page = await service.list_visible_dms(
        current_user_id=current_user.id,
        sidebar_filter=sidebar_filter,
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
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
) -> OpenDmResponse:
    service = ConversationsService(
        session=session,
        rate_limiter=rate_limiter,
        realtime_broker=realtime_broker,
    )
    result = await service.open_or_create_dm(
        current_user_id=current_user.id,
        raw_recipient_id=payload.recipient_id,
    )
    response.status_code = status.HTTP_201_CREATED if result.created else status.HTTP_200_OK
    return OpenDmResponse.from_result(result)


@conversations_router.post(
    "/groups",
    response_model=CreateGroupResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_group(
    payload: CreateGroupRequest,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
) -> CreateGroupResponse:
    service = ConversationsService(
        session=session,
        rate_limiter=rate_limiter,
        realtime_broker=realtime_broker,
    )
    result = await service.create_group(
        current_user_id=current_user.id,
        creator_display_name=current_user.display_name,
        raw_name=payload.name,
        raw_description=payload.description,
        raw_member_ids=payload.member_ids,
    )
    return CreateGroupResponse.from_result(result)


@conversations_router.get(
    "/{conversation_id}",
    response_model=ConversationSummaryResponse,
    status_code=status.HTTP_200_OK,
)
async def get_conversation(
    conversation_id: str,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
) -> ConversationSummaryResponse:
    service = ConversationsService(session=session, realtime_broker=realtime_broker)
    summary = await service.get_conversation(
        current_user_id=current_user.id,
        raw_conversation_id=conversation_id,
    )
    return ConversationSummaryResponse.from_entity(summary)


@conversations_router.get(
    "/{conversation_id}/group",
    response_model=GroupDetailResponse,
    status_code=status.HTTP_200_OK,
)
async def get_group_detail(
    conversation_id: str,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> GroupDetailResponse:
    service = ConversationsService(session=session)
    detail = await service.get_group_detail(
        current_user_id=current_user.id,
        raw_conversation_id=conversation_id,
    )
    return GroupDetailResponse.from_entity(detail)


@conversations_router.patch(
    "/{conversation_id}/group",
    response_model=UpdateGroupResponse,
    status_code=status.HTTP_200_OK,
)
async def update_group(
    conversation_id: str,
    payload: UpdateGroupRequest,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
) -> UpdateGroupResponse:
    service = ConversationsService(
        session=session,
        rate_limiter=rate_limiter,
        realtime_broker=realtime_broker,
    )
    result = await service.update_group(
        current_user_id=current_user.id,
        actor_display_name=current_user.display_name,
        raw_conversation_id=conversation_id,
        raw_name=payload.name,
        raw_description=payload.description,
        description_provided="description" in payload.model_fields_set,
    )
    return UpdateGroupResponse.from_result(result, actor_id=current_user.id)


@conversations_router.post(
    "/{conversation_id}/members",
    response_model=AddGroupMembersResponse,
    status_code=status.HTTP_200_OK,
)
async def add_group_members(
    conversation_id: str,
    payload: AddGroupMembersRequest,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
) -> AddGroupMembersResponse:
    service = ConversationsService(
        session=session,
        rate_limiter=rate_limiter,
        realtime_broker=realtime_broker,
    )
    result = await service.add_group_members(
        current_user_id=current_user.id,
        actor_display_name=current_user.display_name,
        raw_conversation_id=conversation_id,
        raw_user_ids=payload.user_ids,
    )
    return AddGroupMembersResponse.from_result(result, actor_id=current_user.id)


@conversations_router.delete(
    "/{conversation_id}/members/{member_user_id}",
    response_model=RemoveGroupMemberResponse,
    status_code=status.HTTP_200_OK,
)
async def remove_group_member(
    conversation_id: str,
    member_user_id: str,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
    receipt_hook: Annotated[ConversationReceiptHook, Depends(get_conversation_receipt_hook)],
) -> RemoveGroupMemberResponse:
    service = ConversationsService(
        session=session,
        rate_limiter=rate_limiter,
        realtime_broker=realtime_broker,
        receipt_hook=receipt_hook,
    )
    result = await service.remove_group_member(
        current_user_id=current_user.id,
        actor_display_name=current_user.display_name,
        raw_conversation_id=conversation_id,
        raw_member_user_id=member_user_id,
    )
    return RemoveGroupMemberResponse.from_result(result, actor_id=current_user.id)


@conversations_router.patch(
    "/{conversation_id}/members/{member_user_id}/role",
    response_model=UpdateGroupMemberRoleResponse,
    status_code=status.HTTP_200_OK,
)
async def update_group_member_role(
    conversation_id: str,
    member_user_id: str,
    payload: UpdateGroupMemberRoleRequest,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
) -> UpdateGroupMemberRoleResponse:
    service = ConversationsService(
        session=session,
        rate_limiter=rate_limiter,
        realtime_broker=realtime_broker,
    )
    result = await service.update_group_member_role(
        current_user_id=current_user.id,
        actor_display_name=current_user.display_name,
        raw_conversation_id=conversation_id,
        raw_member_user_id=member_user_id,
        new_role=payload.role,
    )
    return UpdateGroupMemberRoleResponse.from_result(result, actor_id=current_user.id)


@conversations_router.post(
    "/{conversation_id}/leave",
    response_model=LeaveGroupResponse,
    status_code=status.HTTP_200_OK,
)
async def leave_group(
    conversation_id: str,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
    receipt_hook: Annotated[ConversationReceiptHook, Depends(get_conversation_receipt_hook)],
) -> LeaveGroupResponse:
    service = ConversationsService(
        session=session,
        rate_limiter=rate_limiter,
        realtime_broker=realtime_broker,
        receipt_hook=receipt_hook,
    )
    result = await service.leave_group(
        current_user_id=current_user.id,
        actor_display_name=current_user.display_name,
        raw_conversation_id=conversation_id,
    )
    return LeaveGroupResponse.from_result(result, actor_id=current_user.id)


@conversations_router.post(
    "/{conversation_id}/remove-from-sidebar",
    response_model=RemoveDepartedGroupResponse,
    status_code=status.HTTP_200_OK,
)
async def remove_departed_group_from_sidebar(
    conversation_id: str,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
) -> RemoveDepartedGroupResponse:
    service = ConversationsService(
        session=session,
        rate_limiter=rate_limiter,
        realtime_broker=realtime_broker,
    )
    result = await service.remove_departed_group_from_sidebar(
        current_user_id=current_user.id,
        raw_conversation_id=conversation_id,
    )
    return RemoveDepartedGroupResponse.from_result(result)


@conversations_router.post(
    "/{conversation_id}/read",
    response_model=MarkReadResponse,
    status_code=status.HTTP_200_OK,
)
async def mark_conversation_read(
    conversation_id: str,
    payload: MarkReadRequest,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
    receipt_hook: Annotated[ConversationReceiptHook, Depends(get_conversation_receipt_hook)],
) -> MarkReadResponse:
    service = ConversationsService(
        session=session,
        rate_limiter=rate_limiter,
        realtime_broker=realtime_broker,
        receipt_hook=receipt_hook,
    )
    result = await service.mark_conversation_read(
        current_user_id=current_user.id,
        raw_conversation_id=conversation_id,
        requested_seq=payload.last_read_seq,
    )
    return MarkReadResponse.from_result(result)


@conversations_router.post(
    "/{conversation_id}/hide",
    response_model=HideConversationResponse,
    status_code=status.HTTP_200_OK,
)
async def hide_conversation(
    conversation_id: str,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
) -> HideConversationResponse:
    service = ConversationsService(
        session=session,
        rate_limiter=rate_limiter,
        realtime_broker=realtime_broker,
    )
    result = await service.hide_conversation(
        current_user_id=current_user.id,
        raw_conversation_id=conversation_id,
    )
    return HideConversationResponse.from_result(result)


@conversations_router.post(
    "/{conversation_id}/clear",
    response_model=ClearConversationResponse,
    status_code=status.HTTP_200_OK,
)
async def clear_conversation(
    conversation_id: str,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
) -> ClearConversationResponse:
    service = ConversationsService(
        session=session,
        rate_limiter=rate_limiter,
        realtime_broker=realtime_broker,
    )
    result = await service.clear_conversation(
        current_user_id=current_user.id,
        raw_conversation_id=conversation_id,
    )
    return ClearConversationResponse.from_result(result)


search_router = APIRouter(prefix="/api/v1", tags=["search"])


@search_router.get(
    "/search",
    response_model=CombinedSearchResponse,
    status_code=status.HTTP_200_OK,
)
async def search_combined(
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    realtime_broker: Annotated[RealtimeBroker, Depends(get_realtime_broker)],
    q: Annotated[str, Query(max_length=100)] = "",
) -> CombinedSearchResponse:
    service = ConversationsService(
        session=session,
        rate_limiter=rate_limiter,
        realtime_broker=realtime_broker,
    )
    result = await service.search_combined(
        current_user_id=current_user.id,
        raw_query=q,
    )
    return CombinedSearchResponse.from_result(result)
