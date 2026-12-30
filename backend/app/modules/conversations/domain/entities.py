from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from app.modules.accounts.domain.entities import DirectoryUserEntry
from app.modules.conversations.domain.errors import (
    ConversationUnavailableError,
    SelfChatNotAllowedError,
)

SidebarFilter = Literal["all", "dm", "groups", "unread"]
GroupRole = Literal["admin", "member"]
MembershipStatus = Literal["active", "left", "removed"]
GROUP_MAX_MEMBERS = 100

MESSAGE_PREVIEW_MAX_LENGTH = 200
_LINE_BREAK_RE = re.compile(r"\r\n|\r|\n")


def format_message_preview(body: str | None) -> str | None:
    if not body:
        return None
    collapsed = _LINE_BREAK_RE.sub(" ", body)
    if len(collapsed) <= MESSAGE_PREVIEW_MAX_LENGTH:
        return collapsed
    return f"{collapsed[:MESSAGE_PREVIEW_MAX_LENGTH]}…"


def format_system_notice_text(
    *,
    notice_type: str | None,
    actor_display_name: str,
    target_display_name: str | None = None,
    new_group_name: str | None = None,
    actor_user_id: UUID | None = None,
    target_user_id: UUID | None = None,
    fallback_body: str = "",
) -> str:
    if notice_type == "group_created":
        return f"{actor_display_name} created the group"
    if notice_type == "group_renamed" and new_group_name:
        return f"{actor_display_name} renamed the group to {new_group_name}"
    if notice_type == "member_added" and target_display_name:
        return f"{actor_display_name} added {target_display_name}"
    if notice_type == "member_removed" and target_display_name:
        return f"{actor_display_name} removed {target_display_name}"
    if notice_type == "member_left":
        return f"{actor_display_name} left"
    if notice_type == "member_promoted":
        if target_display_name is not None:
            return f"{actor_display_name} promoted {target_display_name} to Admin"
        return f"{actor_display_name} became Admin"
    if notice_type == "member_demoted":
        if actor_user_id is not None and target_user_id == actor_user_id:
            return f"{actor_display_name} stepped down as Admin"
        if target_display_name is not None:
            return f"{actor_display_name} removed {target_display_name} as Admin"
    return fallback_body


@dataclass(frozen=True, slots=True)
class VisibilityInterval:
    start_seq: int
    start_at: datetime
    end_seq: int | None


@dataclass(frozen=True, slots=True)
class GroupMemberEntry:
    id: UUID
    display_name: str
    username: str
    role: GroupRole
    joined_at: datetime


@dataclass(frozen=True, slots=True)
class GroupDetail:
    id: UUID
    name: str
    description: str | None
    created_at: datetime
    active_member_count: int
    max_members: int
    viewer_role: GroupRole
    members: list[GroupMemberEntry]


@dataclass(frozen=True, slots=True)
class PartnerPresence:
    is_online: bool
    last_seen_at: datetime | None


@dataclass(frozen=True, slots=True)
class ConversationSummary:
    id: UUID
    type: Literal["dm", "group"]
    partner: DirectoryUserEntry | None
    created_at: datetime
    last_message_at: datetime | None
    title: str | None = None
    effective_activity_at: datetime | None = None
    last_message_preview: str | None = None
    last_message_sender_id: UUID | None = None
    last_message_sender_display_name: str | None = None
    last_message_kind: Literal["user_message", "system_notice"] | None = None
    unread_count: int = 0
    first_unread_seq: int | None = None
    last_read_seq: int | None = None
    is_hidden: bool = False
    is_blocked_by_me: bool = False
    last_message_is_deleted: bool = False
    can_modify_messages: bool = True
    group_description: str | None = None
    active_member_count: int | None = None
    viewer_role: GroupRole | None = None
    membership_status: MembershipStatus | None = None
    partner_presence: PartnerPresence | None = None

    @property
    def resolved_title(self) -> str:
        if self.title is not None:
            return self.title
        if self.partner is not None:
            return self.partner.display_name
        return "Group"

    @property
    def resolved_effective_activity_at(self) -> datetime:
        if self.effective_activity_at is not None:
            return self.effective_activity_at
        return self.last_message_at if self.last_message_at is not None else self.created_at


@dataclass(frozen=True, slots=True)
class ConversationPage:
    items: list[ConversationSummary]
    has_more: bool
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class CombinedSearchResult:
    conversations: list[ConversationSummary]
    users: list[DirectoryUserEntry]


@dataclass(frozen=True, slots=True)
class ReadStateResult:
    conversation_id: UUID
    last_read_seq: int | None
    unread_count: int
    first_unread_seq: int | None
    last_read_at: datetime | None
    advanced: bool


@dataclass(frozen=True, slots=True)
class OpenDmResult:
    conversation: ConversationSummary
    created: bool
    unhidden: bool = False


@dataclass(frozen=True, slots=True)
class ParticipantVisibility:
    conversation_id: UUID
    cleared_at: datetime | None
    cleared_before_seq: int | None
    joined_at: datetime | None = None
    joined_after_seq: int | None = None
    is_read_only: bool = False
    visibility_intervals: tuple[VisibilityInterval, ...] | None = None


@dataclass(frozen=True, slots=True)
class CreateGroupResult:
    conversation: ConversationSummary
    group: GroupDetail
    system_notice_id: UUID
    system_notice_seq: int
    system_notice_body: str
    system_notice_created_at: datetime
    creator_display_name: str
    member_ids: list[UUID]


@dataclass(frozen=True, slots=True)
class UpdateGroupResult:
    group: GroupDetail
    renamed: bool
    description_changed: bool
    effective_activity_at: datetime
    active_member_ids: list[UUID]
    system_notice_id: UUID | None = None
    system_notice_seq: int | None = None
    system_notice_body: str | None = None
    system_notice_created_at: datetime | None = None
    actor_display_name: str | None = None


@dataclass(frozen=True, slots=True)
class AddGroupMembersResult:
    group: GroupDetail
    added_members: list[GroupMemberEntry]
    system_notices: list[tuple[UUID, int, str, datetime, UUID]]
    effective_activity_at: datetime
    active_member_ids: list[UUID]
    actor_display_name: str


@dataclass(frozen=True, slots=True)
class RemoveGroupMemberResult:
    group: GroupDetail
    removed_user_id: UUID
    effective_activity_at: datetime
    remaining_active_member_ids: list[UUID]
    removed_user_summary: ConversationSummary
    system_notice_id: UUID
    system_notice_seq: int
    system_notice_body: str
    system_notice_created_at: datetime
    actor_display_name: str


@dataclass(frozen=True, slots=True)
class UpdateGroupMemberRoleResult:
    group: GroupDetail
    member: GroupMemberEntry
    changed: bool
    effective_activity_at: datetime
    active_member_ids: list[UUID]
    system_notice_id: UUID | None
    system_notice_seq: int | None
    system_notice_type: Literal["member_promoted", "member_demoted"] | None
    system_notice_body: str | None
    system_notice_created_at: datetime | None
    actor_display_name: str


@dataclass(frozen=True, slots=True)
class LeaveGroupResult:
    departed_summary: ConversationSummary
    left_notice_id: UUID
    left_notice_seq: int
    left_notice_body: str
    left_notice_created_at: datetime
    effective_activity_at: datetime
    remaining_active_member_ids: list[UUID]
    remaining_active_member_count: int
    promoted_user_id: UUID | None
    promoted_display_name: str | None
    promoted_notice_id: UUID | None
    promoted_notice_seq: int | None
    promoted_notice_body: str | None
    promoted_notice_created_at: datetime | None
    leaver_display_name: str


@dataclass(frozen=True, slots=True)
class RemoveDepartedGroupResult:
    conversation_id: UUID
    removed: bool


@dataclass(frozen=True, slots=True)
class HideConversationResult:
    conversation_id: UUID
    is_hidden: bool
    changed: bool


@dataclass(frozen=True, slots=True)
class ClearConversationResult:
    conversation_id: UUID
    cleared_at: datetime
    cleared_before_seq: int
    last_read_seq: int | None
    unread_count: int


def canonical_dm_pair(user_a_id: UUID, user_b_id: UUID) -> tuple[UUID, UUID]:
    if user_a_id == user_b_id:
        raise SelfChatNotAllowedError()
    return (user_a_id, user_b_id) if user_a_id < user_b_id else (user_b_id, user_a_id)


def parse_identifier(raw_id: str) -> UUID:
    try:
        return UUID(raw_id.strip())
    except (ValueError, AttributeError) as exc:
        raise ConversationUnavailableError() from exc
