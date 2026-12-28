from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.core.rate_limit import (
    CONVERSATION_CLEAR_USER_RULE,
    CONVERSATION_HIDE_USER_RULE,
)
from app.modules.accounts.domain.entities import DirectoryUserEntry
from app.modules.conversations.domain.entities import (
    ClearConversationResult,
    ConversationSummary,
    HideConversationResult,
    OpenDmResult,
    ParticipantVisibility,
)
from app.modules.realtime.domain.events import (
    ConversationSnapshotPayload,
    DmClearedPayload,
    DmHiddenPayload,
    DmUnhiddenPayload,
    PartnerPayload,
    build_event_envelope,
)


def test_hide_and_clear_rate_limit_rules() -> None:
    assert CONVERSATION_HIDE_USER_RULE.max_attempts == 30
    assert CONVERSATION_HIDE_USER_RULE.window_seconds == 60
    assert CONVERSATION_CLEAR_USER_RULE.max_attempts == 10
    assert CONVERSATION_CLEAR_USER_RULE.window_seconds == 60


def test_dm_control_events_serialize_v1_with_utc_timestamps() -> None:
    conv_id = uuid4()
    partner_id = uuid4()
    now_naive_utc = datetime(2026, 12, 27, 12, 5, 0)
    cleared_at = datetime(2026, 12, 27, 12, 5, 10, 123456, tzinfo=UTC)

    hidden = build_event_envelope(
        "dm_hidden",
        DmHiddenPayload(conversation_id=conv_id),
        occurred_at=now_naive_utc,
    ).to_dict()
    assert hidden["v"] == 1
    assert hidden["type"] == "dm_hidden"
    assert UUID(hidden["event_id"])
    assert hidden["occurred_at"] == "2026-12-27T12:05:00Z"
    assert hidden["payload"] == {"conversation_id": str(conv_id)}

    unhidden = build_event_envelope(
        "dm_unhidden",
        DmUnhiddenPayload(
            conversation=ConversationSnapshotPayload(
                id=conv_id,
                type="dm",
                title="Jordan Lee",
                partner=PartnerPayload(
                    id=partner_id,
                    display_name="Jordan Lee",
                    username="jordan_l",
                ),
                created_at=now_naive_utc,
                last_message_at=now_naive_utc,
                effective_activity_at=now_naive_utc,
                last_message_preview="See you soon",
                last_message_sender_id=partner_id,
                unread_count=3,
                first_unread_seq=8,
                last_read_seq=7,
            )
        ),
        occurred_at=cleared_at,
    ).to_dict()
    assert unhidden["v"] == 1
    assert unhidden["type"] == "dm_unhidden"
    assert unhidden["occurred_at"] == "2026-12-27T12:05:10.123456Z"
    assert unhidden["payload"]["conversation"]["id"] == str(conv_id)
    assert unhidden["payload"]["conversation"]["created_at"] == "2026-12-27T12:05:00Z"
    assert unhidden["payload"]["conversation"]["unread_count"] == 3

    cleared = build_event_envelope(
        "dm_cleared",
        DmClearedPayload(
            conversation_id=conv_id,
            cleared_at=cleared_at,
            cleared_before_seq=10,
            last_read_seq=10,
            unread_count=0,
        ),
        occurred_at=cleared_at,
    ).to_dict()
    assert cleared["v"] == 1
    assert cleared["type"] == "dm_cleared"
    assert cleared["payload"] == {
        "conversation_id": str(conv_id),
        "cleared_at": "2026-12-27T12:05:10.123456Z",
        "cleared_before_seq": 10,
        "last_read_seq": 10,
        "unread_count": 0,
    }


def test_conversation_hide_and_clear_domain_entities() -> None:
    conv_id = uuid4()
    partner_id = uuid4()
    now = datetime(2026, 12, 27, 12, 0, 0, tzinfo=UTC)
    partner = DirectoryUserEntry(id=partner_id, display_name="Jordan Lee", username="jordan_l")

    summary_default = ConversationSummary(
        id=conv_id,
        type="dm",
        partner=partner,
        created_at=now,
        last_message_at=None,
    )
    assert summary_default.is_hidden is False

    summary_hidden = ConversationSummary(
        id=conv_id,
        type="dm",
        partner=partner,
        created_at=now,
        last_message_at=None,
        is_hidden=True,
    )
    assert summary_hidden.is_hidden is True

    open_default = OpenDmResult(conversation=summary_default, created=False)
    assert open_default.unhidden is False

    open_unhidden = OpenDmResult(conversation=summary_default, created=False, unhidden=True)
    assert open_unhidden.unhidden is True

    visibility = ParticipantVisibility(
        conversation_id=conv_id,
        cleared_at=now,
        cleared_before_seq=10,
    )
    assert visibility.conversation_id == conv_id
    assert visibility.cleared_at == now
    assert visibility.cleared_before_seq == 10

    hide_res = HideConversationResult(conversation_id=conv_id, is_hidden=True, changed=True)
    assert hide_res.conversation_id == conv_id
    assert hide_res.is_hidden is True
    assert hide_res.changed is True

    clear_res = ClearConversationResult(
        conversation_id=conv_id,
        cleared_at=now,
        cleared_before_seq=10,
        last_read_seq=10,
        unread_count=0,
    )
    assert clear_res.conversation_id == conv_id
    assert clear_res.cleared_at == now
    assert clear_res.cleared_before_seq == 10
    assert clear_res.last_read_seq == 10
    assert clear_res.unread_count == 0


def test_apply_message_visibility_cutoff_helper() -> None:
    from sqlalchemy import select
    from sqlalchemy.dialects.postgresql.base import PGDialect

    from app.modules.messaging.infrastructure.models import MessageModel
    from app.modules.messaging.infrastructure.repository import (
        apply_message_visibility_cutoff,
    )

    pg_dialect = PGDialect()  # type: ignore[no-untyped-call]
    conv_id = uuid4()
    viewer_id = uuid4()
    base_stmt = select(MessageModel.id).where(MessageModel.conversation_id == conv_id)

    # Null cutoff still applies visible_only_to_user_id fail-closed filter.
    no_cutoff = ParticipantVisibility(
        conversation_id=conv_id,
        cleared_at=None,
        cleared_before_seq=None,
    )
    stmt_unfiltered = apply_message_visibility_cutoff(base_stmt, no_cutoff, viewer_id=viewer_id)
    sql_unfiltered = str(stmt_unfiltered.compile(dialect=pg_dialect))
    assert "messages.created_at, messages.seq" not in sql_unfiltered
    assert "messages.visible_only_to_user_id" in sql_unfiltered

    # Active cutoff appends tuple > (cleared_at, cleared_before_seq).
    cutoff_time = datetime(2026, 12, 27, 12, 5, 0, tzinfo=UTC)
    active_cutoff = ParticipantVisibility(
        conversation_id=conv_id,
        cleared_at=cutoff_time,
        cleared_before_seq=10,
    )
    stmt_filtered = apply_message_visibility_cutoff(base_stmt, active_cutoff, viewer_id=viewer_id)
    sql_filtered = str(
        stmt_filtered.compile(
            dialect=pg_dialect,
            compile_kwargs={"literal_binds": True},
        )
    )
    assert "(messages.created_at, messages.seq) >" in sql_filtered
    assert "messages.visible_only_to_user_id" in sql_filtered
    assert "10" in sql_filtered
