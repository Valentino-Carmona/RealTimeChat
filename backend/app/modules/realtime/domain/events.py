from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal, Protocol
from uuid import UUID, uuid4

EVENT_PROTOCOL_VERSION = 1

EventType = Literal[
    "connected",
    "pong",
    "message_created",
    "read_state_updated",
    "dm_hidden",
    "dm_unhidden",
    "dm_cleared",
    "user_blocked",
    "user_unblocked",
    "message_edited",
    "message_deleted",
    "group_created",
    "group_updated",
    "group_members_added",
    "group_sidebar_removed",
    "presence_updated",
    "typing_updated",
    "message_receipt_updated",
]

GroupAction = Literal[
    "renamed",
    "description_updated",
    "member_added",
    "member_removed",
    "role_promoted",
    "role_demoted",
    "member_left",
]


def format_utc_timestamp(value: datetime) -> str:
    utc_value = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return utc_value.isoformat().replace("+00:00", "Z")


class SerializablePayload(Protocol):
    def to_dict(self) -> dict[str, Any]: ...


@dataclass(frozen=True, slots=True)
class EventEnvelope[TPayload: SerializablePayload]:
    type: EventType
    payload: TPayload
    event_id: UUID = field(default_factory=uuid4)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    v: int = EVENT_PROTOCOL_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "v": self.v,
            "type": self.type,
            "event_id": str(self.event_id),
            "occurred_at": format_utc_timestamp(self.occurred_at),
            "payload": self.payload.to_dict(),
        }


def build_event_envelope[TPayload: SerializablePayload](
    event_type: EventType,
    payload: TPayload,
    *,
    event_id: UUID | None = None,
    occurred_at: datetime | None = None,
) -> EventEnvelope[TPayload]:
    return EventEnvelope(
        type=event_type,
        payload=payload,
        event_id=uuid4() if event_id is None else event_id,
        occurred_at=datetime.now(UTC) if occurred_at is None else occurred_at,
    )


@dataclass(frozen=True, slots=True)
class ConnectedPayload:
    server_time: datetime

    def to_dict(self) -> dict[str, Any]:
        return {"server_time": format_utc_timestamp(self.server_time)}


@dataclass(frozen=True, slots=True)
class PongPayload:
    def to_dict(self) -> dict[str, Any]:
        return {}


@dataclass(frozen=True, slots=True)
class PartnerPayload:
    id: UUID
    display_name: str
    username: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "display_name": self.display_name,
            "username": self.username,
        }


@dataclass(frozen=True, slots=True)
class PartnerPresencePayload:
    is_online: bool
    last_seen_at: datetime | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_online": self.is_online,
            "last_seen_at": (
                None if self.last_seen_at is None else format_utc_timestamp(self.last_seen_at)
            ),
        }


@dataclass(frozen=True, slots=True)
class ConversationSnapshotPayload:
    id: UUID
    type: Literal["dm", "group"]
    title: str
    partner: PartnerPayload | None
    created_at: datetime
    last_message_at: datetime | None
    effective_activity_at: datetime
    last_message_preview: str | None
    last_message_sender_id: UUID | None
    unread_count: int
    first_unread_seq: int | None
    last_read_seq: int | None
    is_blocked_by_me: bool = False
    last_message_is_deleted: bool = False
    can_modify_messages: bool = True
    group_description: str | None = None
    active_member_count: int | None = None
    viewer_role: Literal["admin", "member"] | None = None
    membership_status: Literal["active", "left", "removed"] | None = None
    last_message_sender_display_name: str | None = None
    last_message_kind: Literal["user_message", "system_notice"] | None = None
    partner_presence: PartnerPresencePayload | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "type": self.type,
            "title": self.title,
            "partner": None if self.partner is None else self.partner.to_dict(),
            "created_at": format_utc_timestamp(self.created_at),
            "last_message_at": (
                None if self.last_message_at is None else format_utc_timestamp(self.last_message_at)
            ),
            "effective_activity_at": format_utc_timestamp(self.effective_activity_at),
            "last_message_preview": self.last_message_preview,
            "last_message_sender_id": (
                None if self.last_message_sender_id is None else str(self.last_message_sender_id)
            ),
            "last_message_sender_display_name": self.last_message_sender_display_name,
            "last_message_kind": self.last_message_kind,
            "unread_count": self.unread_count,
            "first_unread_seq": self.first_unread_seq,
            "last_read_seq": self.last_read_seq,
            "is_blocked_by_me": self.is_blocked_by_me,
            "last_message_is_deleted": self.last_message_is_deleted,
            "can_modify_messages": self.can_modify_messages,
            "group_description": self.group_description,
            "active_member_count": self.active_member_count,
            "viewer_role": self.viewer_role,
            "membership_status": self.membership_status,
            "partner_presence": (
                None if self.partner_presence is None else self.partner_presence.to_dict()
            ),
        }


@dataclass(frozen=True, slots=True)
class QuotedMessagePayload:
    id: UUID
    seq: int
    sender_id: UUID | None
    sender_display_name: str | None
    body_snippet: str | None
    is_deleted: bool | None
    is_visible_to_viewer: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "seq": self.seq,
            "sender_id": None if self.sender_id is None else str(self.sender_id),
            "sender_display_name": self.sender_display_name,
            "body_snippet": self.body_snippet,
            "is_deleted": self.is_deleted,
            "is_visible_to_viewer": self.is_visible_to_viewer,
        }


@dataclass(frozen=True, slots=True)
class MessageItemPayload:
    id: UUID
    seq: int
    conversation_id: UUID
    sender_id: UUID
    sender_display_name: str
    body: str
    created_at: datetime
    edited_at: datetime | None = None
    is_deleted: bool = False
    deleted_at: datetime | None = None
    quoted_message: QuotedMessagePayload | None = None
    kind: Literal["user_message", "system_notice"] = "user_message"
    system_notice_type: str | None = None
    receipt_status: Literal["sent", "delivered", "read"] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "seq": self.seq,
            "conversation_id": str(self.conversation_id),
            "kind": self.kind,
            "system_notice_type": self.system_notice_type,
            "sender_id": str(self.sender_id),
            "sender_display_name": self.sender_display_name,
            "body": self.body,
            "created_at": format_utc_timestamp(self.created_at),
            "edited_at": None if self.edited_at is None else format_utc_timestamp(self.edited_at),
            "is_deleted": self.is_deleted,
            "deleted_at": (
                None if self.deleted_at is None else format_utc_timestamp(self.deleted_at)
            ),
            "quoted_message": (
                None if self.quoted_message is None else self.quoted_message.to_dict()
            ),
            "receipt_status": (
                None if self.is_deleted or self.kind == "system_notice" else self.receipt_status
            ),
        }


@dataclass(frozen=True, slots=True)
class MessageCreatedPayload:
    conversation: ConversationSnapshotPayload
    message: MessageItemPayload

    def to_dict(self) -> dict[str, Any]:
        return {
            "conversation": self.conversation.to_dict(),
            "message": self.message.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class ReadStateUpdatedPayload:
    conversation_id: UUID
    last_read_seq: int | None
    unread_count: int
    first_unread_seq: int | None
    last_read_at: datetime | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "conversation_id": str(self.conversation_id),
            "last_read_seq": self.last_read_seq,
            "unread_count": self.unread_count,
            "first_unread_seq": self.first_unread_seq,
            "last_read_at": (
                None if self.last_read_at is None else format_utc_timestamp(self.last_read_at)
            ),
        }


@dataclass(frozen=True, slots=True)
class DmHiddenPayload:
    conversation_id: UUID

    def to_dict(self) -> dict[str, Any]:
        return {"conversation_id": str(self.conversation_id)}


@dataclass(frozen=True, slots=True)
class DmUnhiddenPayload:
    conversation: ConversationSnapshotPayload

    def to_dict(self) -> dict[str, Any]:
        return {"conversation": self.conversation.to_dict()}


@dataclass(frozen=True, slots=True)
class DmClearedPayload:
    conversation_id: UUID
    cleared_at: datetime
    cleared_before_seq: int
    last_read_seq: int | None
    unread_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "conversation_id": str(self.conversation_id),
            "cleared_at": format_utc_timestamp(self.cleared_at),
            "cleared_before_seq": self.cleared_before_seq,
            "last_read_seq": self.last_read_seq,
            "unread_count": self.unread_count,
        }


@dataclass(frozen=True, slots=True)
class BlockedUserPayload:
    id: UUID
    display_name: str
    username: str
    blocked_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "display_name": self.display_name,
            "username": self.username,
            "blocked_at": format_utc_timestamp(self.blocked_at),
        }


@dataclass(frozen=True, slots=True)
class UserBlockedPayload:
    blocked_user: BlockedUserPayload

    def to_dict(self) -> dict[str, Any]:
        return {"blocked_user": self.blocked_user.to_dict()}


@dataclass(frozen=True, slots=True)
class UserUnblockedPayload:
    unblocked_user_id: UUID

    def to_dict(self) -> dict[str, Any]:
        return {"unblocked_user_id": str(self.unblocked_user_id)}


@dataclass(frozen=True, slots=True)
class MessageEditedPayload:
    conversation_id: UUID
    message_id: UUID
    seq: int
    body: str
    edited_at: datetime
    affected_reply_ids: Sequence[UUID]
    updated_preview: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "conversation_id": str(self.conversation_id),
            "message": {
                "id": str(self.message_id),
                "seq": self.seq,
                "body": self.body,
                "edited_at": format_utc_timestamp(self.edited_at),
            },
            "affected_reply_ids": [str(reply_id) for reply_id in self.affected_reply_ids],
            "updated_preview": self.updated_preview,
        }


@dataclass(frozen=True, slots=True)
class MessageDeletedPayload:
    conversation_id: UUID
    message_id: UUID
    seq: int
    affected_reply_ids: Sequence[UUID]
    updated_preview: str | None
    deleted_placeholder: str = "This message was deleted"

    def to_dict(self) -> dict[str, Any]:
        return {
            "conversation_id": str(self.conversation_id),
            "message_id": str(self.message_id),
            "seq": self.seq,
            "deleted_placeholder": self.deleted_placeholder,
            "affected_reply_ids": [str(reply_id) for reply_id in self.affected_reply_ids],
            "updated_preview": self.updated_preview,
        }


@dataclass(frozen=True, slots=True)
class SystemNoticePayload:
    id: UUID
    seq: int
    text: str
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "seq": self.seq,
            "text": self.text,
            "created_at": format_utc_timestamp(self.created_at),
        }


@dataclass(frozen=True, slots=True)
class GroupMemberPayload:
    id: UUID
    display_name: str
    username: str
    role: Literal["admin", "member"]
    joined_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "display_name": self.display_name,
            "username": self.username,
            "role": self.role,
            "joined_at": format_utc_timestamp(self.joined_at),
        }


@dataclass(frozen=True, slots=True)
class GroupCreatedPayload:
    conversation: ConversationSnapshotPayload
    system_notice: MessageItemPayload

    def to_dict(self) -> dict[str, Any]:
        return {
            "conversation": self.conversation.to_dict(),
            "system_notice": self.system_notice.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class GroupUpdatedPayload:
    conversation_id: UUID
    action: GroupAction
    group_name: str
    read_only_for_viewer: bool
    system_notice: MessageItemPayload | SystemNoticePayload | None
    effective_activity_at: datetime
    affected_user_ids: Sequence[UUID]
    group_description: str | None = None
    active_member_count: int | None = None
    viewer_role: Literal["admin", "member"] | None = None
    membership_status: Literal["active", "left", "removed"] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "conversation_id": str(self.conversation_id),
            "action": self.action,
            "group_name": self.group_name,
            "group_description": self.group_description,
            "read_only_for_viewer": self.read_only_for_viewer,
            "active_member_count": self.active_member_count,
            "viewer_role": self.viewer_role,
            "membership_status": self.membership_status,
            "system_notice": (None if self.system_notice is None else self.system_notice.to_dict()),
            "effective_activity_at": format_utc_timestamp(self.effective_activity_at),
            "affected_user_ids": [str(user_id) for user_id in self.affected_user_ids],
        }


@dataclass(frozen=True, slots=True)
class GroupSidebarRemovedPayload:
    conversation_id: UUID

    def to_dict(self) -> dict[str, Any]:
        return {"conversation_id": str(self.conversation_id)}


@dataclass(frozen=True, slots=True)
class GroupMembersAddedPayload:
    conversation: ConversationSnapshotPayload
    active_member_count: int
    added_members: Sequence[GroupMemberPayload]
    system_notices: Sequence[MessageItemPayload]
    effective_activity_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "conversation": self.conversation.to_dict(),
            "active_member_count": self.active_member_count,
            "added_members": [member.to_dict() for member in self.added_members],
            "system_notices": [notice.to_dict() for notice in self.system_notices],
            "effective_activity_at": format_utc_timestamp(self.effective_activity_at),
        }


@dataclass(frozen=True, slots=True)
class PresenceUpdatedPayload:
    user_id: UUID
    presence: PartnerPresencePayload | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_id": str(self.user_id),
            "presence": None if self.presence is None else self.presence.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class TypingUserPayload:
    user_id: UUID
    display_name: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_id": str(self.user_id),
            "display_name": self.display_name,
        }


@dataclass(frozen=True, slots=True)
class TypingUpdatedPayload:
    conversation_id: UUID
    typers: Sequence[TypingUserPayload]

    def to_dict(self) -> dict[str, Any]:
        return {
            "conversation_id": str(self.conversation_id),
            "typers": [typer.to_dict() for typer in self.typers],
        }


@dataclass(frozen=True, slots=True)
class MessageReceiptUpdateItemPayload:
    message_id: UUID
    seq: int
    receipt_status: Literal["sent", "delivered", "read"]

    def to_dict(self) -> dict[str, Any]:
        return {
            "message_id": str(self.message_id),
            "seq": self.seq,
            "receipt_status": self.receipt_status,
        }


@dataclass(frozen=True, slots=True)
class MessageReceiptUpdatedPayload:
    conversation_id: UUID
    updates: Sequence[MessageReceiptUpdateItemPayload]

    def to_dict(self) -> dict[str, Any]:
        return {
            "conversation_id": str(self.conversation_id),
            "updates": [item.to_dict() for item in self.updates],
        }
