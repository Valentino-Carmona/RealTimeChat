from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.core.rate_limit import USER_BLOCK_USER_RULE, USER_UNBLOCK_USER_RULE
from app.modules.accounts.domain.entities import DirectoryUserEntry
from app.modules.blocking.domain.entities import (
    BlockActionResult,
    BlockedUserEntry,
    BlockPairState,
    UnblockActionResult,
)
from app.modules.blocking.domain.errors import (
    ConversationBlockedError,
    SelfBlockNotAllowedError,
    UserUnavailableError,
)
from app.modules.conversations.domain.entities import ConversationSummary
from app.modules.messaging.domain.entities import MessageRecord, SendMessageOutcome
from app.modules.realtime.domain.events import (
    EVENT_PROTOCOL_VERSION,
    BlockedUserPayload,
    ConversationSnapshotPayload,
    PartnerPayload,
    UserBlockedPayload,
    UserUnblockedPayload,
    build_event_envelope,
)


def test_blocking_domain_entities_and_pair_state() -> None:
    user_id = uuid4()
    now = datetime(2026, 12, 27, 12, 10, 0, 123456, tzinfo=UTC)
    entry = BlockedUserEntry(
        id=user_id,
        display_name="Samantha",
        username="sam_dev",
        blocked_at=now,
    )
    action = BlockActionResult(blocked_user=entry, changed=True)
    unblock = UnblockActionResult(unblocked_user_id=user_id, changed=True)

    assert action.blocked_user.id == user_id
    assert action.changed is True
    assert unblock.unblocked_user_id == user_id
    assert unblock.changed is True

    assert BlockPairState(False, False).is_blocked_between is False
    assert BlockPairState(True, False).is_blocked_between is True
    assert BlockPairState(False, True).is_blocked_between is True
    assert BlockPairState(True, True).is_blocked_between is True


@pytest.mark.parametrize(
    ("error", "status_code", "code", "message"),
    [
        (
            SelfBlockNotAllowedError(),
            400,
            "self_block_not_allowed",
            "You cannot block yourself.",
        ),
        (
            UserUnavailableError(),
            404,
            "user_unavailable",
            "That user is not available.",
        ),
        (
            ConversationBlockedError(),
            403,
            "conversation_blocked",
            "Unblock this user to send messages.",
        ),
    ],
)
def test_blocking_domain_errors(
    error: SelfBlockNotAllowedError | UserUnavailableError | ConversationBlockedError,
    status_code: int,
    code: str,
    message: str,
) -> None:
    assert error.status_code == status_code
    assert error.code == code
    assert error.message == message


def test_user_blocked_and_unblocked_ws_event_serialization() -> None:
    user_id = uuid4()
    blocked_at = datetime(2026, 12, 27, 12, 10, 0, 123456, tzinfo=UTC)
    occurred_at = datetime(2026, 12, 27, 12, 10, 0, tzinfo=UTC)

    blocked_env = build_event_envelope(
        "user_blocked",
        UserBlockedPayload(
            blocked_user=BlockedUserPayload(
                id=user_id,
                display_name="Samantha",
                username="sam_dev",
                blocked_at=blocked_at,
            )
        ),
        occurred_at=occurred_at,
    )
    blocked_dict = blocked_env.to_dict()
    assert blocked_dict["v"] == EVENT_PROTOCOL_VERSION
    assert blocked_dict["type"] == "user_blocked"
    assert blocked_dict["occurred_at"] == "2026-12-27T12:10:00Z"
    assert blocked_dict["payload"] == {
        "blocked_user": {
            "id": str(user_id),
            "display_name": "Samantha",
            "username": "sam_dev",
            "blocked_at": "2026-12-27T12:10:00.123456Z",
        }
    }

    unblocked_env = build_event_envelope(
        "user_unblocked",
        UserUnblockedPayload(unblocked_user_id=user_id),
        occurred_at=occurred_at,
    )
    unblocked_dict = unblocked_env.to_dict()
    assert unblocked_dict["v"] == EVENT_PROTOCOL_VERSION
    assert unblocked_dict["type"] == "user_unblocked"
    assert unblocked_dict["payload"] == {"unblocked_user_id": str(user_id)}


def test_conversation_snapshot_and_summary_include_is_blocked_by_me() -> None:
    conv_id = uuid4()
    partner_id = uuid4()
    now = datetime(2026, 12, 27, 12, 0, 0, tzinfo=UTC)

    default_snapshot = ConversationSnapshotPayload(
        id=conv_id,
        type="dm",
        title="Sam",
        partner=PartnerPayload(id=partner_id, display_name="Sam", username="sam"),
        created_at=now,
        last_message_at=None,
        effective_activity_at=now,
        last_message_preview=None,
        last_message_sender_id=None,
        unread_count=0,
        first_unread_seq=None,
        last_read_seq=None,
    )
    assert default_snapshot.to_dict()["is_blocked_by_me"] is False

    blocked_snapshot = ConversationSnapshotPayload(
        id=conv_id,
        type="dm",
        title="Sam",
        partner=PartnerPayload(id=partner_id, display_name="Sam", username="sam"),
        created_at=now,
        last_message_at=None,
        effective_activity_at=now,
        last_message_preview=None,
        last_message_sender_id=None,
        unread_count=0,
        first_unread_seq=None,
        last_read_seq=None,
        is_blocked_by_me=True,
    )
    assert blocked_snapshot.to_dict()["is_blocked_by_me"] is True

    summary = ConversationSummary(
        id=conv_id,
        type="dm",
        partner=DirectoryUserEntry(id=partner_id, display_name="Sam", username="sam"),
        created_at=now,
        last_message_at=None,
    )
    assert summary.is_blocked_by_me is False

    record = MessageRecord(
        id=uuid4(),
        seq=1,
        conversation_id=conv_id,
        sender_id=partner_id,
        sender_display_name="Sam",
        body="Hello",
        created_at=now,
    )
    outcome = SendMessageOutcome(record=record, isolated_to_sender=True)
    assert outcome.record == record
    assert outcome.isolated_to_sender is True


def test_blocking_rate_limit_rules() -> None:
    assert USER_BLOCK_USER_RULE.max_attempts == 20
    assert USER_BLOCK_USER_RULE.window_seconds == 60
    assert USER_UNBLOCK_USER_RULE.max_attempts == 20
    assert USER_UNBLOCK_USER_RULE.window_seconds == 60
