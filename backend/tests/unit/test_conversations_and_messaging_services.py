from __future__ import annotations

from datetime import UTC, datetime
from typing import cast
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import DM_OPEN_USER_RULE, MESSAGE_SEND_USER_RULE, InMemoryRateLimiter
from app.modules.accounts.domain.entities import DirectoryUserEntry
from app.modules.accounts.domain.errors import RateLimitedError
from app.modules.accounts.infrastructure.repository import AccountsRepository
from app.modules.conversations.application.service import ConversationsService
from app.modules.conversations.domain.entities import (
    ConversationPage,
    ConversationSummary,
    ParticipantVisibility,
)
from app.modules.conversations.domain.errors import ConversationUnavailableError
from app.modules.conversations.infrastructure.repository import ConversationsRepository
from app.modules.messaging.application.cursor import encode_message_cursor
from app.modules.messaging.application.service import MessagingService
from app.modules.messaging.domain.entities import MessageRecord, SendMessageOutcome
from app.modules.messaging.domain.errors import MessageValidationError
from app.modules.messaging.infrastructure.repository import MessagingRepository


def _make_summary(conversation_id: UUID, partner_id: UUID) -> ConversationSummary:
    return ConversationSummary(
        id=conversation_id,
        type="dm",
        partner=DirectoryUserEntry(id=partner_id, display_name="Bob", username="bob"),
        created_at=datetime(2026, 12, 26, 12, 0, tzinfo=UTC),
        last_message_at=None,
    )


async def test_conversations_service_uses_injected_repositories() -> None:
    alice_id = uuid4()
    bob_id = uuid4()
    conv_id = uuid4()
    expected = _make_summary(conv_id, bob_id)

    expected_page = ConversationPage(items=[expected], has_more=False, next_cursor=None)
    session = AsyncMock(spec=AsyncSession)
    repo = AsyncMock(spec=ConversationsRepository)
    repo.list_visible_dms.return_value = expected_page
    repo.get_or_create_dm.return_value = (conv_id, True, False)
    repo.get_conversation_for_member.return_value = expected
    repo.is_member.return_value = True

    accounts_repo = AsyncMock(spec=AccountsRepository)
    accounts_repo.get_users_by_ids.return_value = {bob_id: object()}

    service = ConversationsService(
        session=cast(AsyncSession, session),
        rate_limiter=InMemoryRateLimiter(),
        repo=cast(ConversationsRepository, repo),
        accounts_repo=cast(AccountsRepository, accounts_repo),
    )

    listed = await service.list_visible_dms(current_user_id=alice_id, limit=10)
    assert listed == expected_page
    repo.list_visible_dms.assert_awaited_once_with(
        user_id=alice_id, sidebar_filter="all", limit=10, cursor=None
    )

    opened = await service.open_or_create_dm(current_user_id=alice_id, raw_recipient_id=str(bob_id))
    assert opened.created is True
    assert opened.conversation == expected
    session.commit.assert_awaited_once()

    required_id = await service.require_participant(
        current_user_id=alice_id, raw_conversation_id=str(conv_id)
    )
    assert required_id == conv_id


async def test_conversations_service_rejects_missing_partner_and_rate_limit() -> None:
    alice_id = uuid4()
    bob_id = uuid4()

    session = AsyncMock(spec=AsyncSession)
    repo = AsyncMock(spec=ConversationsRepository)
    accounts_repo = AsyncMock(spec=AccountsRepository)
    accounts_repo.get_users_by_ids.return_value = {}
    limiter = InMemoryRateLimiter()

    service = ConversationsService(
        session=cast(AsyncSession, session),
        rate_limiter=limiter,
        repo=cast(ConversationsRepository, repo),
        accounts_repo=cast(AccountsRepository, accounts_repo),
    )

    with pytest.raises(ConversationUnavailableError):
        await service.open_or_create_dm(current_user_id=alice_id, raw_recipient_id=str(bob_id))

    for _ in range(DM_OPEN_USER_RULE.max_attempts):
        limiter.record_hit(f"dm_open:user:{alice_id}", DM_OPEN_USER_RULE)

    with pytest.raises(RateLimitedError):
        await service.open_or_create_dm(current_user_id=alice_id, raw_recipient_id=str(bob_id))


async def test_messaging_service_uses_injected_dependencies_and_validates_body() -> None:
    alice_id = uuid4()
    conv_id = uuid4()
    now = datetime(2026, 12, 26, 12, 5, tzinfo=UTC)
    record = MessageRecord(
        id=uuid4(),
        seq=5,
        conversation_id=conv_id,
        sender_id=alice_id,
        sender_display_name="Alice",
        body="Hello!",
        created_at=now,
    )

    session = AsyncMock(spec=AsyncSession)
    repo = AsyncMock(spec=MessagingRepository)
    repo.list_messages_page.return_value = ([record], True)
    repo.create_message_and_touch_conversation.return_value = SendMessageOutcome(
        record=record,
        isolated_to_sender=False,
    )

    conv_service = AsyncMock(spec=ConversationsService)
    conv_service.require_participant.return_value = conv_id
    conv_service.get_participant_visibility.return_value = ParticipantVisibility(
        conversation_id=conv_id,
        cleared_at=None,
        cleared_before_seq=None,
        is_read_only=False,
    )

    limiter = InMemoryRateLimiter()
    service = MessagingService(
        session=cast(AsyncSession, session),
        rate_limiter=limiter,
        repo=cast(MessagingRepository, repo),
        conversations_service=cast(ConversationsService, conv_service),
    )

    page = await service.list_messages(
        current_user_id=alice_id,
        raw_conversation_id=str(conv_id),
        limit=10,
    )
    assert page.has_more is True
    assert page.items == [record]
    assert page.next_cursor == encode_message_cursor(now, 5)

    sent = await service.send_message(
        current_user_id=alice_id,
        current_user_display_name="Alice",
        raw_conversation_id=str(conv_id),
        raw_body="  Hello!  ",
    )
    assert sent == record
    session.commit.assert_awaited_once()

    with pytest.raises(MessageValidationError):
        await service.send_message(
            current_user_id=alice_id,
            current_user_display_name="Alice",
            raw_conversation_id=str(conv_id),
            raw_body="bad\x00body",
        )

    for _ in range(MESSAGE_SEND_USER_RULE.max_attempts):
        limiter.record_hit(f"msg_send:user:{alice_id}", MESSAGE_SEND_USER_RULE)

    with pytest.raises(RateLimitedError):
        await service.send_message(
            current_user_id=alice_id,
            current_user_display_name="Alice",
            raw_conversation_id=str(conv_id),
            raw_body="blocked",
        )


async def test_post_commit_realtime_publish_failure_does_not_fail_http_operations(
    caplog: pytest.LogCaptureFixture,
) -> None:
    import logging

    from app.modules.conversations.domain.entities import ReadStateResult
    from app.modules.realtime.domain.ports import RealtimeBroker

    alice_id = uuid4()
    bob_id = uuid4()
    conv_id = uuid4()
    now = datetime(2026, 12, 26, 12, 10, tzinfo=UTC)
    record = MessageRecord(
        id=uuid4(),
        seq=6,
        conversation_id=conv_id,
        sender_id=alice_id,
        sender_display_name="Alice",
        body="Hello!",
        created_at=now,
    )
    summary = _make_summary(conv_id, bob_id)

    failing_broker = AsyncMock(spec=RealtimeBroker)
    failing_broker.publish_to_user.side_effect = RuntimeError("broker offline")

    msg_session = AsyncMock(spec=AsyncSession)
    msg_repo = AsyncMock(spec=MessagingRepository)
    msg_repo.create_message_and_touch_conversation.return_value = SendMessageOutcome(
        record=record,
        isolated_to_sender=False,
    )
    conv_service = AsyncMock(spec=ConversationsService)
    conv_service.require_participant.return_value = conv_id
    conv_service.get_participant_visibility.return_value = ParticipantVisibility(
        conversation_id=conv_id,
        cleared_at=None,
        cleared_before_seq=None,
        is_read_only=False,
    )
    conv_service.get_participant_summaries_for_message.return_value = [(bob_id, summary)]

    msg_service = MessagingService(
        session=cast(AsyncSession, msg_session),
        rate_limiter=InMemoryRateLimiter(),
        repo=cast(MessagingRepository, msg_repo),
        conversations_service=cast(ConversationsService, conv_service),
        realtime_broker=cast(RealtimeBroker, failing_broker),
    )

    caplog.set_level(logging.WARNING)
    sent = await msg_service.send_message(
        current_user_id=alice_id,
        current_user_display_name="Alice",
        raw_conversation_id=str(conv_id),
        raw_body="Hello!",
    )
    assert sent == record
    msg_session.commit.assert_awaited_once()
    assert any("message_created" in r.getMessage() for r in caplog.records)

    conv_session = AsyncMock(spec=AsyncSession)
    conv_repo = AsyncMock(spec=ConversationsRepository)
    read_result = ReadStateResult(
        conversation_id=conv_id,
        last_read_seq=6,
        unread_count=0,
        first_unread_seq=None,
        last_read_at=now,
        advanced=True,
    )
    conv_repo.mark_conversation_read.return_value = read_result
    c_service = ConversationsService(
        session=cast(AsyncSession, conv_session),
        rate_limiter=InMemoryRateLimiter(),
        repo=cast(ConversationsRepository, conv_repo),
        accounts_repo=cast(AccountsRepository, AsyncMock(spec=AccountsRepository)),
        realtime_broker=cast(RealtimeBroker, failing_broker),
    )

    caplog.clear()
    returned_read = await c_service.mark_conversation_read(
        current_user_id=alice_id,
        raw_conversation_id=str(conv_id),
        requested_seq=6,
    )
    assert returned_read == read_result
    conv_session.commit.assert_awaited_once()
    assert any("read_state_updated" in r.getMessage() for r in caplog.records)


async def test_messaging_service_edit_delete_search_validation_and_broker_degradation(
    caplog: pytest.LogCaptureFixture,
) -> None:
    import logging

    from app.core.errors import RateLimitedError as CoreRateLimitedError
    from app.core.rate_limit import (
        MESSAGE_DELETE_USER_RULE,
        MESSAGE_EDIT_USER_RULE,
        MESSAGE_SEARCH_USER_RULE,
    )
    from app.modules.messaging.domain.entities import (
        DeleteMessageOutcome,
        EditMessageOutcome,
        MessageSearchMatch,
        MessageSearchResult,
    )
    from app.modules.messaging.domain.errors import (
        MessageModificationForbiddenError,
        MessageNotFoundError,
    )
    from app.modules.realtime.domain.ports import RealtimeBroker

    alice_id = uuid4()
    bob_id = uuid4()
    conv_id = uuid4()
    msg_id = uuid4()
    reply_visible_to_alice = uuid4()
    reply_visible_to_both = uuid4()
    now = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)

    edited_record = MessageRecord(
        id=msg_id,
        seq=10,
        conversation_id=conv_id,
        sender_id=alice_id,
        sender_display_name="Alice",
        body="Updated",
        created_at=now,
        edited_at=now,
    )

    session = AsyncMock(spec=AsyncSession)
    repo = AsyncMock(spec=MessagingRepository)
    repo.edit_message.return_value = (
        EditMessageOutcome(
            record=edited_record,
            changed=True,
            affected_reply_ids=(reply_visible_to_alice, reply_visible_to_both),
            isolated_to_sender=False,
            latest_for_viewer_ids=frozenset({alice_id, bob_id}),
            affected_reply_ids_by_viewer={
                alice_id: (reply_visible_to_alice, reply_visible_to_both),
                bob_id: (reply_visible_to_both,),
            },
        ),
        (alice_id, bob_id),
    )
    repo.delete_message.return_value = (
        DeleteMessageOutcome(
            message_id=msg_id,
            seq=10,
            conversation_id=conv_id,
            deleted_at=now,
            affected_reply_ids=(reply_visible_to_alice, reply_visible_to_both),
            isolated_to_sender=False,
            latest_for_viewer_ids=frozenset({alice_id, bob_id}),
            affected_reply_ids_by_viewer={
                alice_id: (reply_visible_to_alice, reply_visible_to_both),
                bob_id: (reply_visible_to_both,),
            },
        ),
        (alice_id, bob_id),
    )
    repo.search_messages.return_value = MessageSearchResult(
        query="hello",
        total_matches=1,
        matches=[MessageSearchMatch(id=msg_id, seq=10, created_at=now)],
        truncated=False,
    )

    conv_service = AsyncMock(spec=ConversationsService)
    conv_service.get_participant_visibility.return_value = ParticipantVisibility(
        conversation_id=conv_id,
        cleared_at=None,
        cleared_before_seq=None,
        is_read_only=False,
    )

    broker = AsyncMock(spec=RealtimeBroker)
    service = MessagingService(
        session=cast(AsyncSession, session),
        rate_limiter=InMemoryRateLimiter(),
        repo=cast(MessagingRepository, repo),
        conversations_service=cast(ConversationsService, conv_service),
        realtime_broker=cast(RealtimeBroker, broker),
    )

    # Invalid UUID
    with pytest.raises(MessageNotFoundError):
        await service.edit_message(
            current_user_id=alice_id,
            raw_conversation_id=str(conv_id),
            raw_message_id="not-a-uuid",
            raw_body="Updated",
        )
    with pytest.raises(MessageNotFoundError):
        await service.delete_message(
            current_user_id=alice_id,
            raw_conversation_id=str(conv_id),
            raw_message_id="not-a-uuid",
        )

    # NUL byte rejected in search
    with pytest.raises(MessageValidationError):
        await service.search_messages(
            current_user_id=alice_id,
            raw_conversation_id=str(conv_id),
            raw_query="hello\x00world",
        )

    # Successful search
    search_res = await service.search_messages(
        current_user_id=alice_id,
        raw_conversation_id=str(conv_id),
        raw_query="  hello  ",
    )
    assert search_res.total_matches == 1

    # Per-viewer affected_reply_ids filtering on edit and delete
    edited = await service.edit_message(
        current_user_id=alice_id,
        raw_conversation_id=str(conv_id),
        raw_message_id=str(msg_id),
        raw_body="Updated",
    )
    assert edited == edited_record
    edit_calls = {call.args[0]: call.args[1] for call in broker.publish_to_user.await_args_list}
    assert edit_calls[alice_id]["payload"]["affected_reply_ids"] == [
        str(reply_visible_to_alice),
        str(reply_visible_to_both),
    ]
    assert edit_calls[bob_id]["payload"]["affected_reply_ids"] == [str(reply_visible_to_both)]

    broker.publish_to_user.reset_mock()
    deleted = await service.delete_message(
        current_user_id=alice_id,
        raw_conversation_id=str(conv_id),
        raw_message_id=str(msg_id),
    )
    assert deleted.message_id == msg_id
    delete_calls = {call.args[0]: call.args[1] for call in broker.publish_to_user.await_args_list}
    assert delete_calls[alice_id]["payload"]["affected_reply_ids"] == [
        str(reply_visible_to_alice),
        str(reply_visible_to_both),
    ]
    assert delete_calls[bob_id]["payload"]["affected_reply_ids"] == [str(reply_visible_to_both)]

    # Post-commit broker failure degradation
    failing_broker = AsyncMock(spec=RealtimeBroker)
    failing_broker.publish_to_user.side_effect = RuntimeError("broker down")
    degraded_service = MessagingService(
        session=cast(AsyncSession, session),
        rate_limiter=InMemoryRateLimiter(),
        repo=cast(MessagingRepository, repo),
        conversations_service=cast(ConversationsService, conv_service),
        realtime_broker=cast(RealtimeBroker, failing_broker),
    )
    caplog.set_level(logging.WARNING)
    caplog.clear()
    await degraded_service.edit_message(
        current_user_id=alice_id,
        raw_conversation_id=str(conv_id),
        raw_message_id=str(msg_id),
        raw_body="Updated",
    )
    assert any("message_edited" in r.getMessage() for r in caplog.records)
    caplog.clear()
    await degraded_service.delete_message(
        current_user_id=alice_id,
        raw_conversation_id=str(conv_id),
        raw_message_id=str(msg_id),
    )
    assert any("message_deleted" in r.getMessage() for r in caplog.records)

    # Read-only conversation blocks edit and delete
    conv_service.get_participant_visibility.return_value = ParticipantVisibility(
        conversation_id=conv_id,
        cleared_at=None,
        cleared_before_seq=None,
        is_read_only=True,
    )
    with pytest.raises(MessageModificationForbiddenError):
        await service.edit_message(
            current_user_id=alice_id,
            raw_conversation_id=str(conv_id),
            raw_message_id=str(msg_id),
            raw_body="Updated",
        )
    with pytest.raises(MessageModificationForbiddenError):
        await service.delete_message(
            current_user_id=alice_id,
            raw_conversation_id=str(conv_id),
            raw_message_id=str(msg_id),
        )

    # Rate limits
    limited = InMemoryRateLimiter()
    for _ in range(MESSAGE_EDIT_USER_RULE.max_attempts):
        limited.record_hit(f"msg_edit:user:{alice_id}", MESSAGE_EDIT_USER_RULE)
    for _ in range(MESSAGE_DELETE_USER_RULE.max_attempts):
        limited.record_hit(f"msg_delete:user:{alice_id}", MESSAGE_DELETE_USER_RULE)
    for _ in range(MESSAGE_SEARCH_USER_RULE.max_attempts):
        limited.record_hit(f"msg_search:user:{alice_id}", MESSAGE_SEARCH_USER_RULE)

    limited_service = MessagingService(
        session=cast(AsyncSession, session),
        rate_limiter=limited,
        repo=cast(MessagingRepository, repo),
        conversations_service=cast(ConversationsService, conv_service),
    )
    with pytest.raises(CoreRateLimitedError):
        await limited_service.edit_message(
            current_user_id=alice_id,
            raw_conversation_id=str(conv_id),
            raw_message_id=str(msg_id),
            raw_body="Updated",
        )
    with pytest.raises(CoreRateLimitedError):
        await limited_service.delete_message(
            current_user_id=alice_id,
            raw_conversation_id=str(conv_id),
            raw_message_id=str(msg_id),
        )
    with pytest.raises(CoreRateLimitedError):
        await limited_service.search_messages(
            current_user_id=alice_id,
            raw_conversation_id=str(conv_id),
            raw_query="hello",
        )
