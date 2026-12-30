from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from app.modules.realtime.domain import events as rt_events


def test_presence_updated_envelope_online_and_offline() -> None:
    user_id = uuid4()
    now = datetime(2026, 12, 30, 14, 5, 0, tzinfo=UTC)

    presence_cls = getattr(rt_events, "PartnerPresencePayload", None)
    payload_cls = getattr(rt_events, "PresenceUpdatedPayload", None)
    assert presence_cls is not None
    assert payload_cls is not None

    online_env = rt_events.build_event_envelope(
        "presence_updated",
        payload_cls(user_id=user_id, presence=presence_cls(is_online=True, last_seen_at=None)),
        occurred_at=now,
    )
    online_dict = online_env.to_dict()
    assert online_dict["v"] == 1
    assert online_dict["type"] == "presence_updated"
    assert online_dict["payload"] == {
        "user_id": str(user_id),
        "presence": {"is_online": True, "last_seen_at": None},
    }

    offline_env = rt_events.build_event_envelope(
        "presence_updated",
        payload_cls(user_id=user_id, presence=presence_cls(is_online=False, last_seen_at=now)),
        occurred_at=now,
    )
    assert offline_env.to_dict()["payload"] == {
        "user_id": str(user_id),
        "presence": {"is_online": False, "last_seen_at": "2026-12-30T14:05:00Z"},
    }


def test_presence_updated_envelope_null_when_suppressed() -> None:
    user_id = uuid4()
    payload_cls = getattr(rt_events, "PresenceUpdatedPayload", None)
    assert payload_cls is not None

    env = rt_events.build_event_envelope(
        "presence_updated",
        payload_cls(user_id=user_id, presence=None),
    )
    data = env.to_dict()
    assert data["type"] == "presence_updated"
    assert data["payload"] == {"user_id": str(user_id), "presence": None}


def test_typing_updated_envelope_serialization() -> None:
    conv_id = uuid4()
    u1 = uuid4()
    u2 = uuid4()

    typer_cls = getattr(rt_events, "TypingUserPayload", None)
    payload_cls = getattr(rt_events, "TypingUpdatedPayload", None)
    assert typer_cls is not None
    assert payload_cls is not None

    env = rt_events.build_event_envelope(
        "typing_updated",
        payload_cls(
            conversation_id=conv_id,
            typers=(
                typer_cls(user_id=u1, display_name="Alex"),
                typer_cls(user_id=u2, display_name="Sam"),
            ),
        ),
    )
    data = env.to_dict()
    assert data["v"] == 1
    assert data["type"] == "typing_updated"
    assert data["payload"] == {
        "conversation_id": str(conv_id),
        "typers": [
            {"user_id": str(u1), "display_name": "Alex"},
            {"user_id": str(u2), "display_name": "Sam"},
        ],
    }


def test_message_receipt_updated_envelope_serialization() -> None:
    conv_id = uuid4()
    msg_id = uuid4()

    item_cls = getattr(rt_events, "MessageReceiptUpdateItemPayload", None)
    payload_cls = getattr(rt_events, "MessageReceiptUpdatedPayload", None)
    assert item_cls is not None
    assert payload_cls is not None

    env = rt_events.build_event_envelope(
        "message_receipt_updated",
        payload_cls(
            conversation_id=conv_id,
            updates=(item_cls(message_id=msg_id, seq=42, receipt_status="read"),),
        ),
    )
    data = env.to_dict()
    assert data["v"] == 1
    assert data["type"] == "message_receipt_updated"
    assert data["payload"] == {
        "conversation_id": str(conv_id),
        "updates": [
            {"message_id": str(msg_id), "seq": 42, "receipt_status": "read"},
        ],
    }


def test_conversation_snapshot_and_message_item_additive_fields() -> None:
    now = datetime(2026, 12, 30, 14, 5, 0, tzinfo=UTC)
    presence_cls = getattr(rt_events, "PartnerPresencePayload", None)
    assert presence_cls is not None

    snapshot = rt_events.ConversationSnapshotPayload(
        id=uuid4(),
        type="dm",
        title="Alex",
        partner=rt_events.PartnerPayload(id=uuid4(), display_name="Alex", username="alex"),
        created_at=now,
        last_message_at=None,
        effective_activity_at=now,
        last_message_preview=None,
        last_message_sender_id=None,
        unread_count=0,
        first_unread_seq=None,
        last_read_seq=None,
        partner_presence=presence_cls(is_online=True, last_seen_at=None),
    )
    snap_dict = snapshot.to_dict()
    assert snap_dict["partner_presence"] == {"is_online": True, "last_seen_at": None}

    msg = rt_events.MessageItemPayload(
        id=uuid4(),
        seq=1,
        conversation_id=snapshot.id,
        sender_id=uuid4(),
        sender_display_name="Alex",
        body="Hello",
        created_at=now,
        receipt_status="delivered",
    )
    assert msg.to_dict()["receipt_status"] == "delivered"

    deleted_msg = rt_events.MessageItemPayload(
        id=uuid4(),
        seq=2,
        conversation_id=snapshot.id,
        sender_id=uuid4(),
        sender_display_name="Alex",
        body="",
        created_at=now,
        is_deleted=True,
    )
    assert deleted_msg.to_dict()["receipt_status"] is None
