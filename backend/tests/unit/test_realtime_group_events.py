from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from app.modules.realtime.domain import events


def test_group_created_event_serialization() -> None:
    now = datetime(2026, 12, 29, 10, 0, 0, tzinfo=UTC)
    group_id = uuid4()
    creator_id = uuid4()
    notice_id = uuid4()

    snapshot = events.ConversationSnapshotPayload(
        id=group_id,
        type="group",
        title="Study Group",
        partner=None,
        created_at=now,
        last_message_at=now,
        effective_activity_at=now,
        last_message_preview="Elena created the group",
        last_message_sender_id=creator_id,
        last_message_sender_display_name="Elena",
        last_message_kind="system_notice",
        unread_count=0,
        first_unread_seq=None,
        last_read_seq=None,
        group_description="Algorithms",
        active_member_count=2,
        viewer_role="admin",
    )
    notice = events.MessageItemPayload(
        id=notice_id,
        seq=42,
        conversation_id=group_id,
        sender_id=creator_id,
        sender_display_name="Elena",
        body="Elena created the group",
        created_at=now,
        kind="system_notice",
        system_notice_type="group_created",
    )

    payload = events.GroupCreatedPayload(conversation=snapshot, system_notice=notice)
    envelope = events.build_event_envelope("group_created", payload, occurred_at=now)
    data = envelope.to_dict()

    assert data["v"] == 1
    assert data["type"] == "group_created"
    assert data["payload"]["conversation"]["partner"] is None
    assert data["payload"]["conversation"]["type"] == "group"
    assert data["payload"]["conversation"]["group_description"] == "Algorithms"
    assert data["payload"]["conversation"]["active_member_count"] == 2
    assert data["payload"]["conversation"]["viewer_role"] == "admin"
    assert data["payload"]["conversation"]["last_message_sender_display_name"] == "Elena"
    assert data["payload"]["conversation"]["last_message_kind"] == "system_notice"
    assert data["payload"]["system_notice"]["kind"] == "system_notice"
    assert data["payload"]["system_notice"]["system_notice_type"] == "group_created"


def test_group_updated_event_supports_description_only_and_legacy_notice() -> None:
    now = datetime(2026, 12, 29, 10, 10, 0, tzinfo=UTC)
    group_id = uuid4()
    actor_id = uuid4()

    # Description-only update with null system_notice
    desc_payload = events.GroupUpdatedPayload(
        conversation_id=group_id,
        action="description_updated",
        group_name="Algorithms Study",
        group_description="Weekly sessions",
        read_only_for_viewer=False,
        system_notice=None,
        effective_activity_at=now,
        affected_user_ids=[actor_id],
    )
    desc_data = desc_payload.to_dict()
    assert desc_data["action"] == "description_updated"
    assert desc_data["group_description"] == "Weekly sessions"
    assert desc_data["system_notice"] is None

    # Legacy 004 SystemNoticePayload compatibility
    legacy_notice = events.SystemNoticePayload(
        id=uuid4(),
        seq=10,
        text="Elena renamed the group",
        created_at=now,
    )
    legacy_payload = events.GroupUpdatedPayload(
        conversation_id=group_id,
        action="renamed",
        group_name="Algorithms Study",
        read_only_for_viewer=False,
        system_notice=legacy_notice,
        effective_activity_at=now,
        affected_user_ids=[actor_id],
    )
    legacy_data = legacy_payload.to_dict()
    assert legacy_data["group_description"] is None
    assert legacy_data["system_notice"]["text"] == "Elena renamed the group"


def test_group_members_added_event_serialization() -> None:
    now = datetime(2026, 12, 29, 10, 5, 0, tzinfo=UTC)
    group_id = uuid4()
    admin_id = uuid4()
    lucia_id = uuid4()

    snapshot = events.ConversationSnapshotPayload(
        id=group_id,
        type="group",
        title="Study Group",
        partner=None,
        created_at=now,
        last_message_at=now,
        effective_activity_at=now,
        last_message_preview="Elena added Lucia",
        last_message_sender_id=admin_id,
        last_message_sender_display_name="Elena",
        last_message_kind="system_notice",
        unread_count=0,
        first_unread_seq=None,
        last_read_seq=None,
        active_member_count=3,
        viewer_role="member",
    )
    member = events.GroupMemberPayload(
        id=lucia_id,
        display_name="Lucia",
        username="lucia",
        role="member",
        joined_at=now,
    )
    notice = events.MessageItemPayload(
        id=uuid4(),
        seq=51,
        conversation_id=group_id,
        sender_id=admin_id,
        sender_display_name="Elena",
        body="Elena added Lucia",
        created_at=now,
        kind="system_notice",
        system_notice_type="member_added",
    )
    payload = events.GroupMembersAddedPayload(
        conversation=snapshot,
        active_member_count=3,
        added_members=[member],
        system_notices=[notice],
        effective_activity_at=now,
    )
    envelope = events.build_event_envelope("group_members_added", payload, occurred_at=now)
    data = envelope.to_dict()

    assert data["type"] == "group_members_added"
    assert data["payload"]["active_member_count"] == 3
    assert data["payload"]["added_members"][0]["id"] == str(lucia_id)
    assert data["payload"]["added_members"][0]["role"] == "member"
    assert data["payload"]["system_notices"][0]["system_notice_type"] == "member_added"


def test_group_sidebar_removed_event_serialization() -> None:
    now = datetime(2026, 12, 29, 12, 20, 0, tzinfo=UTC)
    group_id = uuid4()
    payload = events.GroupSidebarRemovedPayload(conversation_id=group_id)
    envelope = events.build_event_envelope("group_sidebar_removed", payload, occurred_at=now)
    data = envelope.to_dict()

    assert data["v"] == 1
    assert data["type"] == "group_sidebar_removed"
    assert data["payload"] == {"conversation_id": str(group_id)}


def test_group_updated_and_snapshot_governance_fields() -> None:
    now = datetime(2026, 12, 29, 12, 10, 0, tzinfo=UTC)
    group_id = uuid4()
    user_id = uuid4()

    snapshot = events.ConversationSnapshotPayload(
        id=group_id,
        type="group",
        title="Engineering",
        partner=None,
        created_at=now,
        last_message_at=now,
        effective_activity_at=now,
        last_message_preview="Elena left",
        last_message_sender_id=user_id,
        last_message_sender_display_name="Elena",
        last_message_kind="system_notice",
        unread_count=1,
        first_unread_seq=5,
        last_read_seq=4,
        can_modify_messages=False,
        active_member_count=None,
        viewer_role=None,
        membership_status="left",
    )
    snap_dict = snapshot.to_dict()
    assert snap_dict["membership_status"] == "left"

    updated = events.GroupUpdatedPayload(
        conversation_id=group_id,
        action="member_removed",
        group_name="Engineering",
        read_only_for_viewer=True,
        active_member_count=None,
        viewer_role=None,
        membership_status="removed",
        system_notice=None,
        effective_activity_at=now,
        affected_user_ids=[user_id],
    )
    upd_dict = updated.to_dict()
    assert upd_dict["active_member_count"] is None
    assert upd_dict["viewer_role"] is None
    assert upd_dict["membership_status"] == "removed"
    assert upd_dict["read_only_for_viewer"] is True
