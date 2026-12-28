from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.modules.realtime.domain.events import (
    ConnectedPayload,
    ConversationSnapshotPayload,
    EventEnvelope,
    GroupUpdatedPayload,
    MessageCreatedPayload,
    MessageDeletedPayload,
    MessageEditedPayload,
    MessageItemPayload,
    PartnerPayload,
    PongPayload,
    QuotedMessagePayload,
    ReadStateUpdatedPayload,
    SystemNoticePayload,
    build_event_envelope,
)


def test_event_envelope_connected_and_pong_serialize_v1() -> None:
    now = datetime(2026, 12, 26, 12, 15, 0, tzinfo=UTC)
    connected = build_event_envelope(
        "connected",
        ConnectedPayload(server_time=now),
        occurred_at=now,
    )
    data = connected.to_dict()
    assert data["v"] == 1
    assert data["type"] == "connected"
    assert UUID(data["event_id"])
    assert data["occurred_at"] == "2026-12-26T12:15:00Z"
    assert data["payload"] == {"server_time": "2026-12-26T12:15:00Z"}

    pong = build_event_envelope("pong", PongPayload(), occurred_at=now)
    pong_data = pong.to_dict()
    assert pong_data["v"] == 1
    assert pong_data["type"] == "pong"
    assert pong_data["payload"] == {}


def test_message_created_and_read_state_updated_payloads() -> None:
    conv_id = uuid4()
    sender_id = uuid4()
    msg_id = uuid4()
    now = datetime(2026, 12, 26, 12, 15, 0, tzinfo=UTC)

    created = MessageCreatedPayload(
        conversation=ConversationSnapshotPayload(
            id=conv_id,
            type="dm",
            title="Alice Vance",
            partner=PartnerPayload(id=sender_id, display_name="Alice Vance", username="alice_v"),
            created_at=now,
            last_message_at=now,
            effective_activity_at=now,
            last_message_preview="Hey! Are we still on for 5?",
            last_message_sender_id=sender_id,
            unread_count=1,
            first_unread_seq=42,
            last_read_seq=41,
        ),
        message=MessageItemPayload(
            id=msg_id,
            seq=42,
            conversation_id=conv_id,
            sender_id=sender_id,
            sender_display_name="Alice Vance",
            body="Hey! Are we still on for 5?",
            created_at=now,
        ),
    )
    envelope: EventEnvelope[MessageCreatedPayload] = build_event_envelope(
        "message_created",
        created,
        occurred_at=now,
    )
    payload = envelope.to_dict()["payload"]
    assert payload["conversation"]["id"] == str(conv_id)
    assert payload["conversation"]["partner"]["username"] == "alice_v"
    assert payload["conversation"]["unread_count"] == 1
    assert payload["conversation"]["first_unread_seq"] == 42
    assert payload["message"]["id"] == str(msg_id)
    assert payload["message"]["seq"] == 42
    assert payload["message"]["body"] == "Hey! Are we still on for 5?"

    read_state = build_event_envelope(
        "read_state_updated",
        ReadStateUpdatedPayload(
            conversation_id=conv_id,
            last_read_seq=42,
            unread_count=0,
            first_unread_seq=None,
            last_read_at=now,
        ),
        occurred_at=now,
    )
    rs_payload = read_state.to_dict()["payload"]
    assert rs_payload == {
        "conversation_id": str(conv_id),
        "last_read_seq": 42,
        "unread_count": 0,
        "first_unread_seq": None,
        "last_read_at": "2026-12-26T12:15:00Z",
    }


def test_extensible_seam_event_schemas_serialize_cleanly() -> None:
    conv_id = uuid4()
    msg_id = uuid4()
    reply_id = uuid4()
    user_id = uuid4()
    now = datetime(2026, 12, 26, 12, 16, 0, tzinfo=UTC)

    edited = build_event_envelope(
        "message_edited",
        MessageEditedPayload(
            conversation_id=conv_id,
            message_id=msg_id,
            seq=42,
            body="Updated text",
            edited_at=now,
            affected_reply_ids=[reply_id],
            updated_preview="Updated text",
        ),
        occurred_at=now,
    ).to_dict()
    assert edited["type"] == "message_edited"
    assert edited["payload"]["message"] == {
        "id": str(msg_id),
        "seq": 42,
        "body": "Updated text",
        "edited_at": "2026-12-26T12:16:00Z",
    }
    assert edited["payload"]["affected_reply_ids"] == [str(reply_id)]

    deleted = build_event_envelope(
        "message_deleted",
        MessageDeletedPayload(
            conversation_id=conv_id,
            message_id=msg_id,
            seq=42,
            affected_reply_ids=[reply_id],
            updated_preview="This message was deleted",
        ),
        occurred_at=now,
    ).to_dict()
    assert deleted["type"] == "message_deleted"
    assert deleted["payload"]["deleted_placeholder"] == "This message was deleted"

    grouped = build_event_envelope(
        "group_updated",
        GroupUpdatedPayload(
            conversation_id=conv_id,
            action="renamed",
            group_name="Design Team",
            read_only_for_viewer=False,
            system_notice=SystemNoticePayload(
                id=msg_id,
                seq=55,
                text="Alice renamed the group to Design Team",
                created_at=now,
            ),
            effective_activity_at=now,
            affected_user_ids=[user_id],
        ),
        occurred_at=now,
    ).to_dict()
    assert grouped["type"] == "group_updated"
    assert grouped["payload"]["action"] == "renamed"
    assert grouped["payload"]["group_name"] == "Design Team"
    assert grouped["payload"]["affected_user_ids"] == [str(user_id)]
    assert grouped["payload"]["system_notice"]["seq"] == 55


def test_quoted_message_and_snapshot_lifecycle_fields_serialize() -> None:
    conv_id = uuid4()
    sender_id = uuid4()
    orig_id = uuid4()
    msg_id = uuid4()
    now = datetime(2026, 12, 28, 14, 0, 0, tzinfo=UTC)

    snapshot = ConversationSnapshotPayload(
        id=conv_id,
        type="dm",
        title="Alice Vance",
        partner=PartnerPayload(id=sender_id, display_name="Alice Vance", username="alice_v"),
        created_at=now,
        last_message_at=now,
        effective_activity_at=now,
        last_message_preview="This message was deleted",
        last_message_sender_id=sender_id,
        unread_count=0,
        first_unread_seq=None,
        last_read_seq=42,
        is_blocked_by_me=False,
        last_message_is_deleted=True,
        can_modify_messages=False,
    )
    snap_dict = snapshot.to_dict()
    assert snap_dict["last_message_is_deleted"] is True
    assert snap_dict["can_modify_messages"] is False

    quoted = QuotedMessagePayload(
        id=orig_id,
        seq=40,
        sender_id=sender_id,
        sender_display_name="Alice Vance",
        body_snippet="Meet at 4",
        is_deleted=False,
        is_visible_to_viewer=True,
    )
    msg_payload = MessageItemPayload(
        id=msg_id,
        seq=42,
        conversation_id=conv_id,
        sender_id=sender_id,
        sender_display_name="Bob",
        body="See you then!",
        created_at=now,
        edited_at=None,
        is_deleted=False,
        deleted_at=None,
        quoted_message=quoted,
    )
    msg_dict = msg_payload.to_dict()
    assert msg_dict["edited_at"] is None
    assert msg_dict["is_deleted"] is False
    assert msg_dict["deleted_at"] is None
    assert msg_dict["quoted_message"] == {
        "id": str(orig_id),
        "seq": 40,
        "sender_id": str(sender_id),
        "sender_display_name": "Alice Vance",
        "body_snippet": "Meet at 4",
        "is_deleted": False,
        "is_visible_to_viewer": True,
    }
