from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.accounts.api.schemas import DirectoryUserEntryResponse
from app.modules.conversations.domain.entities import (
    AddGroupMembersResult,
    ClearConversationResult,
    CombinedSearchResult,
    ConversationSummary,
    CreateGroupResult,
    GroupDetail,
    GroupMemberEntry,
    GroupRole,
    HideConversationResult,
    LeaveGroupResult,
    MembershipStatus,
    OpenDmResult,
    PartnerPresence,
    ReadStateResult,
    RemoveDepartedGroupResult,
    RemoveGroupMemberResult,
    UpdateGroupMemberRoleResult,
    UpdateGroupResult,
)

MAX_BIGINT = 9_223_372_036_854_775_807


class OpenDmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient_id: str


class MarkReadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    last_read_seq: int | None = Field(default=None, ge=0, le=MAX_BIGINT)


class MarkReadResponse(BaseModel):
    conversation_id: UUID
    last_read_seq: int | None
    unread_count: int
    first_unread_seq: int | None
    last_read_at: datetime | None

    @classmethod
    def from_result(cls, result: ReadStateResult) -> MarkReadResponse:
        return cls(
            conversation_id=result.conversation_id,
            last_read_seq=result.last_read_seq,
            unread_count=result.unread_count,
            first_unread_seq=result.first_unread_seq,
            last_read_at=result.last_read_at,
        )


class HideConversationResponse(BaseModel):
    conversation_id: UUID
    is_hidden: bool

    @classmethod
    def from_result(cls, result: HideConversationResult) -> HideConversationResponse:
        return cls(
            conversation_id=result.conversation_id,
            is_hidden=result.is_hidden,
        )


class ClearConversationResponse(BaseModel):
    conversation_id: UUID
    cleared_at: datetime
    cleared_before_seq: int
    last_read_seq: int | None
    unread_count: int

    @classmethod
    def from_result(cls, result: ClearConversationResult) -> ClearConversationResponse:
        return cls(
            conversation_id=result.conversation_id,
            cleared_at=result.cleared_at,
            cleared_before_seq=result.cleared_before_seq,
            last_read_seq=result.last_read_seq,
            unread_count=result.unread_count,
        )


class PartnerPresenceResponse(BaseModel):
    is_online: bool
    last_seen_at: datetime | None

    @classmethod
    def from_entity(cls, entity: PartnerPresence) -> PartnerPresenceResponse:
        return cls(
            is_online=entity.is_online,
            last_seen_at=entity.last_seen_at,
        )


class ConversationSummaryResponse(BaseModel):
    id: UUID
    type: Literal["dm", "group"]
    title: str
    partner: DirectoryUserEntryResponse | None
    created_at: datetime
    last_message_at: datetime | None
    effective_activity_at: datetime
    last_message_preview: str | None
    last_message_sender_id: UUID | None
    last_message_sender_display_name: str | None = None
    last_message_kind: Literal["user_message", "system_notice"] | None = None
    unread_count: int
    first_unread_seq: int | None
    last_read_seq: int | None
    is_hidden: bool = False
    is_blocked_by_me: bool = False
    last_message_is_deleted: bool = False
    can_modify_messages: bool = True
    group_description: str | None = None
    active_member_count: int | None = None
    viewer_role: GroupRole | None = None
    membership_status: MembershipStatus | None = None
    partner_presence: PartnerPresenceResponse | None = None

    @classmethod
    def from_entity(cls, entity: ConversationSummary) -> ConversationSummaryResponse:
        return cls(
            id=entity.id,
            type=entity.type,
            title=entity.resolved_title,
            partner=(
                None
                if entity.partner is None
                else DirectoryUserEntryResponse.from_entity(entity.partner)
            ),
            created_at=entity.created_at,
            last_message_at=entity.last_message_at,
            effective_activity_at=entity.resolved_effective_activity_at,
            last_message_preview=entity.last_message_preview,
            last_message_sender_id=entity.last_message_sender_id,
            last_message_sender_display_name=entity.last_message_sender_display_name,
            last_message_kind=entity.last_message_kind,
            unread_count=entity.unread_count,
            first_unread_seq=entity.first_unread_seq,
            last_read_seq=entity.last_read_seq,
            is_hidden=entity.is_hidden,
            is_blocked_by_me=entity.is_blocked_by_me,
            last_message_is_deleted=entity.last_message_is_deleted,
            can_modify_messages=entity.can_modify_messages,
            group_description=entity.group_description,
            active_member_count=entity.active_member_count,
            viewer_role=entity.viewer_role,
            membership_status=entity.membership_status,
            partner_presence=(
                None
                if entity.partner_presence is None
                else PartnerPresenceResponse.from_entity(entity.partner_presence)
            ),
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


class CombinedSearchResponse(BaseModel):
    conversations: list[ConversationSummaryResponse]
    users: list[DirectoryUserEntryResponse]

    @classmethod
    def from_result(cls, result: CombinedSearchResult) -> CombinedSearchResponse:
        return cls(
            conversations=[
                ConversationSummaryResponse.from_entity(item) for item in result.conversations
            ],
            users=[DirectoryUserEntryResponse.from_entity(user) for user in result.users],
        )


class GroupMemberResponse(BaseModel):
    id: UUID
    display_name: str
    username: str
    role: GroupRole
    joined_at: datetime

    @classmethod
    def from_entity(cls, entity: GroupMemberEntry) -> GroupMemberResponse:
        return cls(
            id=entity.id,
            display_name=entity.display_name,
            username=entity.username,
            role=entity.role,
            joined_at=entity.joined_at,
        )


class GroupDetailResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    created_at: datetime
    active_member_count: int
    max_members: int
    viewer_role: GroupRole
    members: list[GroupMemberResponse]

    @classmethod
    def from_entity(cls, entity: GroupDetail) -> GroupDetailResponse:
        return cls(
            id=entity.id,
            name=entity.name,
            description=entity.description,
            created_at=entity.created_at,
            active_member_count=entity.active_member_count,
            max_members=entity.max_members,
            viewer_role=entity.viewer_role,
            members=[GroupMemberResponse.from_entity(m) for m in entity.members],
        )


class GroupSystemNoticeResponse(BaseModel):
    id: UUID
    seq: int
    conversation_id: UUID
    kind: Literal["system_notice"] = "system_notice"
    system_notice_type: str
    sender_id: UUID
    sender_display_name: str
    body: str
    created_at: datetime
    edited_at: datetime | None = None
    is_deleted: bool = False
    deleted_at: datetime | None = None
    quoted_message: None = None


class CreateGroupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    description: str | None = None
    member_ids: list[str]


class CreateGroupResponse(BaseModel):
    conversation: ConversationSummaryResponse
    group: GroupDetailResponse
    system_notice: GroupSystemNoticeResponse

    @classmethod
    def from_result(cls, result: CreateGroupResult) -> CreateGroupResponse:
        return cls(
            conversation=ConversationSummaryResponse.from_entity(result.conversation),
            group=GroupDetailResponse.from_entity(result.group),
            system_notice=GroupSystemNoticeResponse(
                id=result.system_notice_id,
                seq=result.system_notice_seq,
                conversation_id=result.group.id,
                system_notice_type="group_created",
                sender_id=result.member_ids[0],
                sender_display_name=result.creator_display_name,
                body=result.system_notice_body,
                created_at=result.system_notice_created_at,
            ),
        )


class AddGroupMembersRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_ids: list[str]


class UpdateGroupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    description: str | None = None


class UpdateGroupResponse(BaseModel):
    group: GroupDetailResponse
    renamed: bool
    description_changed: bool
    system_notice: GroupSystemNoticeResponse | None

    @classmethod
    def from_result(
        cls,
        result: UpdateGroupResult,
        *,
        actor_id: UUID,
    ) -> UpdateGroupResponse:
        system_notice: GroupSystemNoticeResponse | None = None
        if (
            result.system_notice_id is not None
            and result.system_notice_seq is not None
            and result.system_notice_body is not None
            and result.system_notice_created_at is not None
            and result.actor_display_name is not None
        ):
            system_notice = GroupSystemNoticeResponse(
                id=result.system_notice_id,
                seq=result.system_notice_seq,
                conversation_id=result.group.id,
                system_notice_type="group_renamed",
                sender_id=actor_id,
                sender_display_name=result.actor_display_name,
                body=result.system_notice_body,
                created_at=result.system_notice_created_at,
            )
        return cls(
            group=GroupDetailResponse.from_entity(result.group),
            renamed=result.renamed,
            description_changed=result.description_changed,
            system_notice=system_notice,
        )


class AddGroupMembersResponse(BaseModel):
    group: GroupDetailResponse
    added_members: list[GroupMemberResponse]
    system_notices: list[GroupSystemNoticeResponse]

    @classmethod
    def from_result(
        cls,
        result: AddGroupMembersResult,
        *,
        actor_id: UUID,
    ) -> AddGroupMembersResponse:
        return cls(
            group=GroupDetailResponse.from_entity(result.group),
            added_members=[GroupMemberResponse.from_entity(m) for m in result.added_members],
            system_notices=[
                GroupSystemNoticeResponse(
                    id=n_id,
                    seq=n_seq,
                    conversation_id=result.group.id,
                    system_notice_type="member_added",
                    sender_id=actor_id,
                    sender_display_name=result.actor_display_name,
                    body=n_body,
                    created_at=n_created_at,
                )
                for n_id, n_seq, n_body, n_created_at, _ in result.system_notices
            ],
        )


class RemoveGroupMemberResponse(BaseModel):
    group: GroupDetailResponse
    removed_user_id: UUID
    system_notice: GroupSystemNoticeResponse

    @classmethod
    def from_result(
        cls,
        result: RemoveGroupMemberResult,
        *,
        actor_id: UUID,
    ) -> RemoveGroupMemberResponse:
        return cls(
            group=GroupDetailResponse.from_entity(result.group),
            removed_user_id=result.removed_user_id,
            system_notice=GroupSystemNoticeResponse(
                id=result.system_notice_id,
                seq=result.system_notice_seq,
                conversation_id=result.group.id,
                system_notice_type="member_removed",
                sender_id=actor_id,
                sender_display_name=result.actor_display_name,
                body=result.system_notice_body,
                created_at=result.system_notice_created_at,
            ),
        )


class LeaveGroupResponse(BaseModel):
    conversation: ConversationSummaryResponse
    system_notice: GroupSystemNoticeResponse

    @classmethod
    def from_result(
        cls,
        result: LeaveGroupResult,
        *,
        actor_id: UUID,
    ) -> LeaveGroupResponse:
        return cls(
            conversation=ConversationSummaryResponse.from_entity(result.departed_summary),
            system_notice=GroupSystemNoticeResponse(
                id=result.left_notice_id,
                seq=result.left_notice_seq,
                conversation_id=result.departed_summary.id,
                system_notice_type="member_left",
                sender_id=actor_id,
                sender_display_name=result.leaver_display_name,
                body=result.left_notice_body,
                created_at=result.left_notice_created_at,
            ),
        )


class UpdateGroupMemberRoleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: GroupRole


class UpdateGroupMemberRoleResponse(BaseModel):
    group: GroupDetailResponse
    member: GroupMemberResponse
    changed: bool
    system_notice: GroupSystemNoticeResponse | None

    @classmethod
    def from_result(
        cls,
        result: UpdateGroupMemberRoleResult,
        *,
        actor_id: UUID,
    ) -> UpdateGroupMemberRoleResponse:
        system_notice: GroupSystemNoticeResponse | None = None
        if (
            result.changed
            and result.system_notice_id is not None
            and result.system_notice_seq is not None
            and result.system_notice_type is not None
            and result.system_notice_body is not None
            and result.system_notice_created_at is not None
        ):
            system_notice = GroupSystemNoticeResponse(
                id=result.system_notice_id,
                seq=result.system_notice_seq,
                conversation_id=result.group.id,
                system_notice_type=result.system_notice_type,
                sender_id=actor_id,
                sender_display_name=result.actor_display_name,
                body=result.system_notice_body,
                created_at=result.system_notice_created_at,
            )
        return cls(
            group=GroupDetailResponse.from_entity(result.group),
            member=GroupMemberResponse.from_entity(result.member),
            changed=result.changed,
            system_notice=system_notice,
        )


class RemoveDepartedGroupResponse(BaseModel):
    conversation_id: UUID
    removed: bool

    @classmethod
    def from_result(cls, result: RemoveDepartedGroupResult) -> RemoveDepartedGroupResponse:
        return cls(
            conversation_id=result.conversation_id,
            removed=result.removed,
        )
