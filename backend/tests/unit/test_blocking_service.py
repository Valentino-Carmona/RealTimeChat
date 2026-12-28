from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.core.errors import RateLimitedError
from app.core.rate_limit import RateLimitDecision, RateLimitRule
from app.modules.blocking.application.service import BlockingService
from app.modules.blocking.domain.entities import (
    BlockActionResult,
    BlockedUserEntry,
    BlockPairState,
    UnblockActionResult,
)
from app.modules.blocking.domain.errors import (
    SelfBlockNotAllowedError,
    UserUnavailableError,
)


class _FakeSession:
    def __init__(self) -> None:
        self.commits = 0

    async def commit(self) -> None:
        self.commits += 1


class _FakeRateLimiter:
    def __init__(self, *, allowed: bool = True, retry_after: int = 12) -> None:
        self.allowed = allowed
        self.retry_after = retry_after
        self.calls: list[tuple[str, RateLimitRule]] = []

    def check(self, key: str, rule: RateLimitRule) -> RateLimitDecision:
        self.calls.append((key, rule))
        return RateLimitDecision(allowed=self.allowed, retry_after_seconds=self.retry_after)

    def peek(self, key: str, rule: RateLimitRule) -> RateLimitDecision:
        return self.check(key, rule)

    def record_hit(self, key: str, rule: RateLimitRule) -> None:
        pass

    def reset(self, key: str) -> None:
        pass

    def reset_all(self) -> None:
        pass


class _FakeBroker:
    def __init__(self, *, should_fail: bool = False) -> None:
        self.should_fail = should_fail
        self.events: list[tuple[UUID, dict[str, Any]]] = []

    async def publish_to_user(self, user_id: UUID, event: dict[str, Any]) -> None:
        if self.should_fail:
            raise RuntimeError("broker offline")
        self.events.append((user_id, event))


class _FakeBlockingRepo:
    def __init__(
        self,
        *,
        block_result: BlockActionResult | None = None,
        unblock_result: UnblockActionResult | None = None,
        blocked_list: list[BlockedUserEntry] | None = None,
    ) -> None:
        self.block_result = block_result
        self.unblock_result = unblock_result
        self.blocked_list = blocked_list or []

    async def block_user(
        self, *, blocker_id: UUID, blocked_id: UUID, now_utc: datetime
    ) -> BlockActionResult | None:
        return self.block_result

    async def unblock_user(self, *, blocker_id: UUID, blocked_id: UUID) -> UnblockActionResult:
        assert self.unblock_result is not None
        return self.unblock_result

    async def list_blocked_users(self, *, blocker_id: UUID) -> list[BlockedUserEntry]:
        return self.blocked_list

    async def is_blocked(self, *, blocker_id: UUID, blocked_id: UUID) -> bool:
        return False

    async def is_blocked_between(self, *, user_a_id: UUID, user_b_id: UUID) -> bool:
        return False

    async def get_block_state_between(
        self, *, viewer_id: UUID, partner_id: UUID
    ) -> BlockPairState:
        return BlockPairState(False, False)

    async def get_blocked_partner_ids(
        self, *, blocker_id: UUID, candidate_ids: set[UUID]
    ) -> set[UUID]:
        return set()


@pytest.mark.asyncio
async def test_block_user_publishes_only_when_changed_and_survives_broker_error() -> None:
    actor = uuid4()
    target = uuid4()
    entry = BlockedUserEntry(
        id=target,
        display_name="Bob",
        username="bob",
        blocked_at=datetime(2026, 12, 27, 12, 0, tzinfo=UTC),
    )

    session = _FakeSession()
    broker = _FakeBroker()
    service = BlockingService(
        session=session,  # type: ignore[arg-type]
        repo=_FakeBlockingRepo(block_result=BlockActionResult(entry, changed=True)),  # type: ignore[arg-type]
        realtime_broker=broker,  # type: ignore[arg-type]
    )
    res = await service.block_user(current_user_id=actor, raw_target_user_id=str(target))
    assert res.changed is True
    assert session.commits == 1
    assert len(broker.events) == 1
    assert broker.events[0][0] == actor
    assert broker.events[0][1]["type"] == "user_blocked"

    # changed=False suppresses WS event.
    broker_dup = _FakeBroker()
    service_dup = BlockingService(
        session=_FakeSession(),  # type: ignore[arg-type]
        repo=_FakeBlockingRepo(block_result=BlockActionResult(entry, changed=False)),  # type: ignore[arg-type]
        realtime_broker=broker_dup,  # type: ignore[arg-type]
    )
    await service_dup.block_user(current_user_id=actor, raw_target_user_id=str(target))
    assert broker_dup.events == []

    # Broker failure post-commit does not fail the request.
    service_fail = BlockingService(
        session=_FakeSession(),  # type: ignore[arg-type]
        repo=_FakeBlockingRepo(block_result=BlockActionResult(entry, changed=True)),  # type: ignore[arg-type]
        realtime_broker=_FakeBroker(should_fail=True),  # type: ignore[arg-type]
    )
    res_fail = await service_fail.block_user(current_user_id=actor, raw_target_user_id=str(target))
    assert res_fail.blocked_user.id == target


@pytest.mark.asyncio
async def test_block_user_validation_and_rate_limit() -> None:
    actor = uuid4()
    service_rl = BlockingService(
        session=_FakeSession(),  # type: ignore[arg-type]
        rate_limiter=_FakeRateLimiter(allowed=False, retry_after=15),
        repo=_FakeBlockingRepo(),  # type: ignore[arg-type]
    )
    with pytest.raises(RateLimitedError) as exc_info:
        await service_rl.block_user(current_user_id=actor, raw_target_user_id=str(uuid4()))
    assert exc_info.value.headers == {"Retry-After": "15"}

    service = BlockingService(
        session=_FakeSession(),  # type: ignore[arg-type]
        repo=_FakeBlockingRepo(block_result=None),  # type: ignore[arg-type]
    )
    with pytest.raises(UserUnavailableError):
        await service.block_user(current_user_id=actor, raw_target_user_id="not-a-uuid")
    with pytest.raises(SelfBlockNotAllowedError):
        await service.block_user(current_user_id=actor, raw_target_user_id=str(actor))
    with pytest.raises(UserUnavailableError):
        await service.block_user(current_user_id=actor, raw_target_user_id=str(uuid4()))


@pytest.mark.asyncio
async def test_unblock_user_and_list_blocked_users_branches() -> None:
    actor = uuid4()
    target = uuid4()
    entry = BlockedUserEntry(
        id=target,
        display_name="Bob",
        username="bob",
        blocked_at=datetime(2026, 12, 27, 12, 0, tzinfo=UTC),
    )

    broker = _FakeBroker()
    service = BlockingService(
        session=_FakeSession(),  # type: ignore[arg-type]
        repo=_FakeBlockingRepo(  # type: ignore[arg-type]
            unblock_result=UnblockActionResult(unblocked_user_id=target, changed=True),
            blocked_list=[entry],
        ),
        realtime_broker=broker,  # type: ignore[arg-type]
    )
    res = await service.unblock_user(current_user_id=actor, raw_target_user_id=str(target))
    assert res.changed is True
    assert broker.events[0][1]["type"] == "user_unblocked"
    assert await service.list_blocked_users(current_user_id=actor) == [entry]

    # Broker failure post-commit does not fail unblock.
    service_fail = BlockingService(
        session=_FakeSession(),  # type: ignore[arg-type]
        repo=_FakeBlockingRepo(  # type: ignore[arg-type]
            unblock_result=UnblockActionResult(unblocked_user_id=target, changed=True)
        ),
        realtime_broker=_FakeBroker(should_fail=True),  # type: ignore[arg-type]
    )
    await service_fail.unblock_user(current_user_id=actor, raw_target_user_id=str(target))

    # Rate limit enforced on unblock and list.
    service_rl = BlockingService(
        session=_FakeSession(),  # type: ignore[arg-type]
        rate_limiter=_FakeRateLimiter(allowed=False, retry_after=9),
        repo=_FakeBlockingRepo(),  # type: ignore[arg-type]
    )
    with pytest.raises(RateLimitedError):
        await service_rl.unblock_user(current_user_id=actor, raw_target_user_id=str(target))
    with pytest.raises(RateLimitedError):
        await service_rl.list_blocked_users(current_user_id=actor)
