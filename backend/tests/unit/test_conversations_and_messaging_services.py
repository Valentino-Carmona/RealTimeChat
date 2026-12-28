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
