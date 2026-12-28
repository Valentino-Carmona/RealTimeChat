from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.modules.messaging.domain.entities import (
    DELETED_MESSAGE_PLACEHOLDER,
    DeleteMessageOutcome,
    EditMessageOutcome,
    MessageRecord,
    MessageSearchMatch,
    MessageSearchResult,
    QuotedMessageRecord,
)
from app.modules.messaging.domain.errors import (
    InvalidQuotedMessageError,
    MessageAlreadyDeletedError,
    MessageModificationForbiddenError,
    MessageNotFoundError,
    MessageWindowExpiredError,
)
from app.modules.messaging.domain.validators import (
    MESSAGE_EDIT_DELETE_WINDOW,
    escape_like_literal,
    is_within_edit_delete_window,
)


def test_quoted_message_record_and_extended_message_record() -> None:
    orig_id = uuid4()
    conv_id = uuid4()
    sender_id = uuid4()
    now = datetime(2026, 12, 28, 14, 0, 0, tzinfo=UTC)

    quoted = QuotedMessageRecord(
        id=orig_id,
        seq=10,
        sender_id=sender_id,
        sender_display_name="Alice",
        body_snippet="Hello world",
        is_deleted=False,
        is_visible_to_viewer=True,
    )
    msg = MessageRecord(
        id=uuid4(),
        seq=11,
        conversation_id=conv_id,
        sender_id=uuid4(),
        sender_display_name="Bob",
        body="Reply",
        created_at=now,
        edited_at=None,
        deleted_at=None,
        quoted_message=quoted,
    )
    assert msg.is_deleted is False
    assert msg.quoted_message == quoted

    deleted_msg = MessageRecord(
        id=uuid4(),
        seq=12,
        conversation_id=conv_id,
        sender_id=sender_id,
        sender_display_name="Alice",
        body=DELETED_MESSAGE_PLACEHOLDER,
        created_at=now,
        edited_at=None,
        deleted_at=now + timedelta(minutes=2),
        quoted_message=None,
    )
    assert deleted_msg.is_deleted is True
    assert deleted_msg.body == "This message was deleted"


def test_outcomes_and_search_entities() -> None:
    now = datetime(2026, 12, 28, 14, 0, 0, tzinfo=UTC)
    conv_id = uuid4()
    msg_id = uuid4()
    viewer_id = uuid4()
    record = MessageRecord(
        id=msg_id,
        seq=1,
        conversation_id=conv_id,
        sender_id=viewer_id,
        sender_display_name="Alice",
        body="Edited body",
        created_at=now,
        edited_at=now + timedelta(minutes=1),
    )
    edit_outcome = EditMessageOutcome(
        record=record,
        changed=True,
        affected_reply_ids=(uuid4(),),
        isolated_to_sender=False,
        latest_for_viewer_ids=frozenset({viewer_id}),
    )
    assert edit_outcome.changed is True
    assert viewer_id in edit_outcome.latest_for_viewer_ids

    del_outcome = DeleteMessageOutcome(
        message_id=msg_id,
        seq=1,
        conversation_id=conv_id,
        deleted_at=now + timedelta(minutes=2),
        affected_reply_ids=(),
        isolated_to_sender=True,
        latest_for_viewer_ids=frozenset({viewer_id}),
    )
    assert del_outcome.isolated_to_sender is True

    match = MessageSearchMatch(id=msg_id, seq=1, created_at=now)
    result = MessageSearchResult(
        query="deadline",
        total_matches=1,
        matches=[match],
        truncated=False,
    )
    assert result.total_matches == 1
    assert result.matches == [match]
    assert result.truncated is False


def test_domain_errors_status_codes_and_neutral_messages() -> None:
    not_found = MessageNotFoundError()
    assert not_found.status_code == 404
    assert not_found.code == "message_not_found"

    forbidden = MessageModificationForbiddenError()
    assert forbidden.status_code == 403
    assert forbidden.code == "message_modification_forbidden"
    assert "block" not in forbidden.message.lower()

    already_deleted = MessageAlreadyDeletedError()
    assert already_deleted.status_code == 409
    assert already_deleted.code == "message_already_deleted"

    expired = MessageWindowExpiredError()
    assert expired.status_code == 409
    assert expired.code == "message_window_expired"
    assert "15-minute" in expired.message

    invalid_quote = InvalidQuotedMessageError()
    assert invalid_quote.status_code == 400
    assert invalid_quote.code == "invalid_quoted_message"


def test_is_within_edit_delete_window_exact_boundary() -> None:
    assert MESSAGE_EDIT_DELETE_WINDOW == timedelta(minutes=15)
    created_at = datetime(2026, 12, 28, 14, 0, 0, tzinfo=UTC)

    assert is_within_edit_delete_window(created_at, created_at) is True
    assert is_within_edit_delete_window(created_at, created_at + timedelta(minutes=14, seconds=59))
    assert is_within_edit_delete_window(created_at, created_at + timedelta(minutes=15)) is True
    assert (
        is_within_edit_delete_window(
            created_at,
            created_at + timedelta(minutes=15, microseconds=1),
        )
        is False
    )
    assert (
        is_within_edit_delete_window(created_at, created_at + timedelta(minutes=16)) is False
    )

    # Naive datetime treated as UTC
    naive_created = datetime(2026, 12, 28, 14, 0, 0)
    assert is_within_edit_delete_window(naive_created, created_at + timedelta(minutes=15)) is True
    assert (
        is_within_edit_delete_window(naive_created, created_at + timedelta(minutes=15, seconds=1))
        is False
    )


def test_escape_like_literal_escapes_wildcards_and_backslash() -> None:
    assert escape_like_literal("deadline") == "deadline"
    assert escape_like_literal(r"100% _test\path") == r"100\% \_test\\path"
    assert escape_like_literal("a*b.c+d?e[f](g)^h$i") == "a*b.c+d?e[f](g)^h$i"
