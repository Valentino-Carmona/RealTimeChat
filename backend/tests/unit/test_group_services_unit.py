from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import cast
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import RateLimitedError
from app.core.rate_limit import (
    GROUP_CREATE_USER_RULE,
    GROUP_MEMBERS_ADD_USER_RULE,
    GROUP_UPDATE_USER_RULE,
    InMemoryRateLimiter,
)
from app.modules.accounts.domain.entities import DirectoryUserEntry
from app.modules.accounts.infrastructure.repository import AccountsRepository
from app.modules.blocking.domain.ports import BlockingQueryPort
from app.modules.conversations.application.service import ConversationsService
from app.modules.conversations.domain.entities import (
    GROUP_MAX_MEMBERS,
    ConversationSummary,
    GroupDetail,
    GroupMemberEntry,
    format_system_notice_text,
)
from app.modules.conversations.domain.errors import (
    ConversationUnavailableError,
    ConversationValidationError,
    GroupAdminRequiredError,
    GroupInvalidMembersError,
    GroupMemberAlreadyExistsError,
    GroupMemberNotAllowedError,
)
from app.modules.conversations.infrastructure.repository import ConversationsRepository
from app.modules.messaging.infrastructure.repository import is_message_row_visible_to_viewer
from app.modules.realtime.domain.ports import RealtimeBroker


def _make_group_summary(
    *,
    conv_id: object,
    name: str = "Team",
    description: str | None = "Desc",
    member_count: int = 2,
    viewer_role: str = "admin",
) -> ConversationSummary:
    now = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
    return ConversationSummary(
        id=conv_id,  # type: ignore[arg-type]
        type="group",
        title=name,
        partner=None,
        created_at=now,
        last_message_at=now,
        effective_activity_at=now,
        group_description=description,
        active_member_count=member_count,
        viewer_role=viewer_role,  # type: ignore[arg-type]
    )


def test_format_system_notice_text_variants_and_fallback() -> None:
    assert (
        format_system_notice_text(notice_type="group_created", actor_display_name="Alice")
        == "Alice created the group"
    )
    assert (
        format_system_notice_text(
            notice_type="group_renamed",
            actor_display_name="Alice",
            new_group_name="Core Team",
        )
        == "Alice renamed the group to Core Team"
    )
    assert (
        format_system_notice_text(
            notice_type="member_added",
            actor_display_name="Alice",
            target_display_name="Bob",
        )
        == "Alice added Bob"
    )
    assert (
        format_system_notice_text(
            notice_type="member_left",
            actor_display_name="Bob",
            fallback_body="Bob left the group",
        )
        == "Bob left"
    )
    assert (
        format_system_notice_text(
            notice_type="unknown_notice_type",
            actor_display_name="Bob",
            fallback_body="Fallback notice",
        )
        == "Fallback notice"
    )
    assert (
        format_system_notice_text(
            notice_type="member_removed",
            actor_display_name="Alice",
            target_display_name="Bob",
            fallback_body="Alice removed Bob",
        )
        == "Alice removed Bob"
    )
    assert (
        format_system_notice_text(
            notice_type="unknown_type",
            actor_display_name="Alice",
            fallback_body="Fallback notice",
        )
        == "Fallback notice"
    )


def test_is_message_row_visible_to_viewer_enforces_join_and_clear_cutoffs() -> None:
    viewer_id = uuid4()
    other_id = uuid4()
    joined_at = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)

    # Pre-join seq hidden
    assert (
        is_message_row_visible_to_viewer(
            viewer_id=viewer_id,
            message_seq=10,
            message_created_at=joined_at,
            visible_only_to_user_id=None,
            cleared_at=None,
            cleared_before_seq=None,
            joined_at=joined_at,
            joined_after_seq=10,
        )
        is False
    )
    # Pre-join timestamp hidden even with higher seq
    assert (
        is_message_row_visible_to_viewer(
            viewer_id=viewer_id,
            message_seq=11,
            message_created_at=joined_at - timedelta(seconds=1),
            visible_only_to_user_id=None,
            cleared_at=None,
            cleared_before_seq=None,
            joined_at=joined_at,
            joined_after_seq=10,
        )
        is False
    )
    # Isolated to another user hidden
    assert (
        is_message_row_visible_to_viewer(
            viewer_id=viewer_id,
            message_seq=12,
            message_created_at=joined_at,
            visible_only_to_user_id=other_id,
            cleared_at=None,
            cleared_before_seq=None,
            joined_at=joined_at,
            joined_after_seq=10,
        )
        is False
    )
    # Cleared message hidden
    assert (
        is_message_row_visible_to_viewer(
            viewer_id=viewer_id,
            message_seq=12,
            message_created_at=joined_at,
            visible_only_to_user_id=None,
            cleared_at=joined_at,
            cleared_before_seq=12,
            joined_at=joined_at,
            joined_after_seq=10,
        )
        is False
    )
    # Valid post-join message visible
    assert (
        is_message_row_visible_to_viewer(
            viewer_id=viewer_id,
            message_seq=13,
            message_created_at=joined_at,
            visible_only_to_user_id=None,
            cleared_at=joined_at,
            cleared_before_seq=12,
            joined_at=joined_at,
            joined_after_seq=10,
        )
        is True
    )


async def test_create_group_validation_blocking_rate_limit_and_broker_degradation(
    caplog: pytest.LogCaptureFixture,
) -> None:
    alice_id = uuid4()
    bob_id = uuid4()
    conv_id = uuid4()
    notice_id = uuid4()
    now = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)

    session = AsyncMock(spec=AsyncSession)
    repo = AsyncMock(spec=ConversationsRepository)
    accounts_repo = AsyncMock(spec=AccountsRepository)
    blocking = AsyncMock(spec=BlockingQueryPort)
    broker = AsyncMock(spec=RealtimeBroker)
    broker.publish_to_user.side_effect = RuntimeError("broker offline")

    bob_entry = DirectoryUserEntry(id=bob_id, display_name="Bob", username="bob")
    accounts_repo.get_users_by_ids.return_value = {bob_id: bob_entry}
    blocking.has_any_blocker_among.return_value = False
    repo.create_group.return_value = (conv_id, notice_id, 1, "Alice created the group")
    summary = _make_group_summary(conv_id=conv_id, name="Backend", description="Core")
    repo.get_conversation_for_member.return_value = summary
    repo.get_group_members_sorted.return_value = [
        GroupMemberEntry(
            id=alice_id, display_name="Alice", username="alice", role="admin", joined_at=now
        ),
        GroupMemberEntry(
            id=bob_id, display_name="Bob", username="bob", role="member", joined_at=now
        ),
    ]

    limiter = InMemoryRateLimiter()
    service = ConversationsService(
        session=cast(AsyncSession, session),
        rate_limiter=limiter,
        repo=cast(ConversationsRepository, repo),
        accounts_repo=cast(AccountsRepository, accounts_repo),
        blocking_queries=cast(BlockingQueryPort, blocking),
        realtime_broker=cast(RealtimeBroker, broker),
    )

    caplog.set_level(logging.WARNING)
    result = await service.create_group(
        current_user_id=alice_id,
        creator_display_name="Alice",
        raw_name="Backend",
        raw_description="Core",
        raw_member_ids=[str(bob_id)],
    )
    assert result.group.id == conv_id
    assert result.group.active_member_count == 2
    session.commit.assert_awaited_once()
    assert any("group_created" in r.getMessage() for r in caplog.records)

    with pytest.raises(ConversationValidationError):
        await service.create_group(
            current_user_id=alice_id,
            creator_display_name="Alice",
            raw_name="   ",
            raw_description=None,
            raw_member_ids=[str(bob_id)],
        )

    with pytest.raises(GroupInvalidMembersError):
        await service.create_group(
            current_user_id=alice_id,
            creator_display_name="Alice",
            raw_name="Backend",
            raw_description=None,
            raw_member_ids=["not-a-uuid"],
        )

    blocking.has_any_blocker_among.return_value = True
    with pytest.raises(GroupMemberNotAllowedError):
        await service.create_group(
            current_user_id=alice_id,
            creator_display_name="Alice",
            raw_name="Backend",
            raw_description=None,
            raw_member_ids=[str(bob_id)],
        )

    for _ in range(GROUP_CREATE_USER_RULE.max_attempts):
        limiter.record_hit(f"group_create:user:{alice_id}", GROUP_CREATE_USER_RULE)
    with pytest.raises(RateLimitedError):
        await service.create_group(
            current_user_id=alice_id,
            creator_display_name="Alice",
            raw_name="Backend",
            raw_description=None,
            raw_member_ids=[str(bob_id)],
        )


async def test_add_group_members_and_update_group_broker_degradation_and_guards(
    caplog: pytest.LogCaptureFixture,
) -> None:
    alice_id = uuid4()
    bob_id = uuid4()
    carol_id = uuid4()
    conv_id = uuid4()
    notice_id = uuid4()
    now = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)

    carol_entry = DirectoryUserEntry(id=carol_id, display_name="Carol", username="carol")
    members_after_add = [
        GroupMemberEntry(
            id=alice_id, display_name="Alice", username="alice", role="admin", joined_at=now
        ),
        GroupMemberEntry(
            id=bob_id, display_name="Bob", username="bob", role="member", joined_at=now
        ),
        GroupMemberEntry(
            id=carol_id, display_name="Carol", username="carol", role="member", joined_at=now
        ),
    ]
    summary = _make_group_summary(conv_id=conv_id, name="Backend", member_count=3)

    session = AsyncMock(spec=AsyncSession)
    repo = AsyncMock(spec=ConversationsRepository)
    accounts_repo = AsyncMock(spec=AccountsRepository)
    blocking = AsyncMock(spec=BlockingQueryPort)
    broker = AsyncMock(spec=RealtimeBroker)
    broker.publish_to_user.side_effect = RuntimeError("broker offline")

    repo.lock_group_and_get_active_members.return_value = (
        "Backend",
        "Core",
        now,
        now,
        {alice_id: "admin", bob_id: "member"},
    )
    accounts_repo.get_users_by_ids.return_value = {carol_id: carol_entry}
    blocking.has_any_blocker_among.return_value = False
    repo.add_group_members.return_value = (
        now,
        [members_after_add[2]],
        [(notice_id, 2, "Alice added Carol", now, carol_id)],
    )
    repo.get_group_members_sorted.return_value = members_after_add
    repo.get_conversations_for_members.return_value = {
        alice_id: summary,
        bob_id: summary,
        carol_id: summary,
    }
    repo.update_group.return_value = (
        now,
        (notice_id, 3, 'Alice renamed the group to "Platform"', now),
    )

    limiter = InMemoryRateLimiter()
    service = ConversationsService(
        session=cast(AsyncSession, session),
        rate_limiter=limiter,
        repo=cast(ConversationsRepository, repo),
        accounts_repo=cast(AccountsRepository, accounts_repo),
        blocking_queries=cast(BlockingQueryPort, blocking),
        realtime_broker=cast(RealtimeBroker, broker),
    )

    caplog.set_level(logging.WARNING)
    add_result = await service.add_group_members(
        current_user_id=alice_id,
        actor_display_name="Alice",
        raw_conversation_id=str(conv_id),
        raw_user_ids=[str(carol_id)],
    )
    assert add_result.group.active_member_count == 3
    repo.get_conversations_for_members.assert_awaited_once()
    assert any("group_members_added" in r.getMessage() for r in caplog.records)

    with pytest.raises(GroupAdminRequiredError):
        await service.add_group_members(
            current_user_id=bob_id,
            actor_display_name="Bob",
            raw_conversation_id=str(conv_id),
            raw_user_ids=[str(carol_id)],
        )

    with pytest.raises(GroupMemberAlreadyExistsError):
        await service.add_group_members(
            current_user_id=alice_id,
            actor_display_name="Alice",
            raw_conversation_id=str(conv_id),
            raw_user_ids=[str(bob_id)],
        )

    caplog.clear()
    update_result = await service.update_group(
        current_user_id=alice_id,
        actor_display_name="Alice",
        raw_conversation_id=str(conv_id),
        raw_name="Platform",
        raw_description="Core",
        description_provided=True,
    )
    assert update_result.renamed is True
    assert any("group_updated" in r.getMessage() for r in caplog.records)

    with pytest.raises(GroupAdminRequiredError):
        await service.update_group(
            current_user_id=bob_id,
            actor_display_name="Bob",
            raw_conversation_id=str(conv_id),
            raw_name="Nope",
            raw_description=None,
            description_provided=False,
        )

    detail = GroupDetail(
        id=conv_id,
        name="Platform",
        description="Core",
        created_at=now,
        active_member_count=3,
        max_members=GROUP_MAX_MEMBERS,
        viewer_role="admin",
        members=members_after_add,
    )
    repo.get_group_detail.return_value = detail
    assert (
        await service.get_group_detail(current_user_id=alice_id, raw_conversation_id=str(conv_id))
        == detail
    )
    repo.get_group_detail.return_value = None
    with pytest.raises(ConversationUnavailableError):
        await service.get_group_detail(current_user_id=alice_id, raw_conversation_id=str(conv_id))

    for _ in range(GROUP_MEMBERS_ADD_USER_RULE.max_attempts):
        limiter.record_hit(f"group_members_add:user:{alice_id}", GROUP_MEMBERS_ADD_USER_RULE)
    with pytest.raises(RateLimitedError):
        await service.add_group_members(
            current_user_id=alice_id,
            actor_display_name="Alice",
            raw_conversation_id=str(conv_id),
            raw_user_ids=[str(carol_id)],
        )

    for _ in range(GROUP_UPDATE_USER_RULE.max_attempts):
        limiter.record_hit(f"group_update:user:{alice_id}", GROUP_UPDATE_USER_RULE)
    with pytest.raises(RateLimitedError):
        await service.update_group(
            current_user_id=alice_id,
            actor_display_name="Alice",
            raw_conversation_id=str(conv_id),
            raw_name="Platform",
            raw_description="Core",
            description_provided=True,
        )
