from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import RateLimitedError
from app.core.rate_limit import (
    USER_BLOCK_USER_RULE,
    USER_BLOCKS_LIST_USER_RULE,
    USER_UNBLOCK_USER_RULE,
    RateLimiter,
)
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
from app.modules.blocking.domain.ports import BlockPresenceNotifier
from app.modules.blocking.infrastructure.repository import BlockingRepository
from app.modules.realtime.domain.events import (
    BlockedUserPayload,
    UserBlockedPayload,
    UserUnblockedPayload,
    build_event_envelope,
)
from app.modules.realtime.domain.ports import RealtimeBroker

logger = logging.getLogger(__name__)


def _parse_user_id(raw_id: str) -> UUID:
    try:
        return UUID(raw_id.strip())
    except (ValueError, AttributeError) as exc:
        raise UserUnavailableError() from exc


class BlockingService:
    def __init__(
        self,
        *,
        session: AsyncSession,
        rate_limiter: RateLimiter | None = None,
        repo: BlockingRepository | None = None,
        realtime_broker: RealtimeBroker | None = None,
        presence_notifier: BlockPresenceNotifier | None = None,
    ) -> None:
        self._session = session
        self._rate_limiter = rate_limiter
        self._repo = repo if repo is not None else BlockingRepository(session)
        self._realtime_broker = realtime_broker
        self._presence_notifier = presence_notifier

    async def block_user(
        self,
        *,
        current_user_id: UUID,
        raw_target_user_id: str,
    ) -> BlockActionResult:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"block_user:user:{current_user_id}",
                USER_BLOCK_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        target_user_id = _parse_user_id(raw_target_user_id)
        if target_user_id == current_user_id:
            raise SelfBlockNotAllowedError()

        now_utc = datetime.now(UTC)
        result = await self._repo.block_user(
            blocker_id=current_user_id,
            blocked_id=target_user_id,
            now_utc=now_utc,
        )
        if result is None:
            raise UserUnavailableError()

        await self._session.commit()

        if result.changed and self._realtime_broker is not None:
            try:
                event = build_event_envelope(
                    "user_blocked",
                    UserBlockedPayload(
                        blocked_user=BlockedUserPayload(
                            id=result.blocked_user.id,
                            display_name=result.blocked_user.display_name,
                            username=result.blocked_user.username,
                            blocked_at=result.blocked_user.blocked_at,
                        )
                    ),
                )
                await self._realtime_broker.publish_to_user(current_user_id, event.to_dict())
            except Exception:
                logger.warning(
                    "Post-commit realtime publish failed for user_blocked",
                    extra={
                        "event": "realtime_publish_failed",
                        "event_type": "user_blocked",
                    },
                )
        if result.changed and self._presence_notifier is not None:
            try:
                await self._presence_notifier.on_block_state_changed(
                    user_a_id=current_user_id,
                    user_b_id=target_user_id,
                    is_blocked=True,
                )
            except Exception:
                logger.warning(
                    "Post-commit presence notification failed for block_user",
                    extra={"event": "block_presence_notify_failed"},
                )

        return result

    async def unblock_user(
        self,
        *,
        current_user_id: UUID,
        raw_target_user_id: str,
    ) -> UnblockActionResult:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"unblock_user:user:{current_user_id}",
                USER_UNBLOCK_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        target_user_id = _parse_user_id(raw_target_user_id)
        result = await self._repo.unblock_user(
            blocker_id=current_user_id,
            blocked_id=target_user_id,
        )
        await self._session.commit()

        if result.changed and self._realtime_broker is not None:
            try:
                event = build_event_envelope(
                    "user_unblocked",
                    UserUnblockedPayload(unblocked_user_id=result.unblocked_user_id),
                )
                await self._realtime_broker.publish_to_user(current_user_id, event.to_dict())
            except Exception:
                logger.warning(
                    "Post-commit realtime publish failed for user_unblocked",
                    extra={
                        "event": "realtime_publish_failed",
                        "event_type": "user_unblocked",
                    },
                )
        if result.changed and self._presence_notifier is not None:
            try:
                await self._presence_notifier.on_block_state_changed(
                    user_a_id=current_user_id,
                    user_b_id=result.unblocked_user_id,
                    is_blocked=False,
                )
            except Exception:
                logger.warning(
                    "Post-commit presence notification failed for unblock_user",
                    extra={"event": "unblock_presence_notify_failed"},
                )

        return result

    async def list_blocked_users(
        self,
        *,
        current_user_id: UUID,
    ) -> list[BlockedUserEntry]:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"list_blocks:user:{current_user_id}",
                USER_BLOCKS_LIST_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)
        return await self._repo.list_blocked_users(blocker_id=current_user_id)

    async def is_blocked(self, *, blocker_id: UUID, blocked_id: UUID) -> bool:
        return await self._repo.is_blocked(blocker_id=blocker_id, blocked_id=blocked_id)

    async def is_blocked_between(self, *, user_a_id: UUID, user_b_id: UUID) -> bool:
        return await self._repo.is_blocked_between(user_a_id=user_a_id, user_b_id=user_b_id)

    async def get_block_state_between(
        self,
        *,
        viewer_id: UUID,
        partner_id: UUID,
    ) -> BlockPairState:
        return await self._repo.get_block_state_between(
            viewer_id=viewer_id,
            partner_id=partner_id,
        )

    async def get_blocked_partner_ids(
        self,
        *,
        blocker_id: UUID,
        candidate_ids: set[UUID],
    ) -> set[UUID]:
        return await self._repo.get_blocked_partner_ids(
            blocker_id=blocker_id,
            candidate_ids=candidate_ids,
        )
