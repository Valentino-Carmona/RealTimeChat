from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import DM_OPEN_USER_RULE, RateLimiter
from app.modules.accounts.domain.errors import RateLimitedError
from app.modules.accounts.infrastructure.repository import AccountsRepository
from app.modules.conversations.application.cursor import decode_sidebar_cursor
from app.modules.conversations.domain.entities import (
    ConversationPage,
    ConversationSummary,
    OpenDmResult,
    canonical_dm_pair,
    parse_identifier,
)
from app.modules.conversations.domain.errors import ConversationUnavailableError
from app.modules.conversations.infrastructure.repository import (
    DEFAULT_SIDEBAR_PAGE_SIZE,
    ConversationsRepository,
)


class ConversationsService:
    def __init__(
        self,
        *,
        session: AsyncSession,
        rate_limiter: RateLimiter | None = None,
        repo: ConversationsRepository | None = None,
        accounts_repo: AccountsRepository | None = None,
    ) -> None:
        self._session = session
        self._rate_limiter = rate_limiter
        self._repo = repo if repo is not None else ConversationsRepository(session)
        self._accounts_repo = (
            accounts_repo if accounts_repo is not None else AccountsRepository(session)
        )

    async def list_visible_dms(
        self,
        *,
        current_user_id: UUID,
        limit: int = DEFAULT_SIDEBAR_PAGE_SIZE,
        cursor: str | None = None,
    ) -> ConversationPage:
        decoded_cursor = decode_sidebar_cursor(cursor) if cursor is not None else None
        return await self._repo.list_visible_dms(
            user_id=current_user_id,
            limit=limit,
            cursor=decoded_cursor,
        )

    async def open_or_create_dm(
        self,
        *,
        current_user_id: UUID,
        raw_recipient_id: str,
    ) -> OpenDmResult:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"dm_open:user:{current_user_id}",
                DM_OPEN_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        recipient_id = parse_identifier(raw_recipient_id)
        low_id, high_id = canonical_dm_pair(current_user_id, recipient_id)

        users = await self._accounts_repo.get_users_by_ids({recipient_id})
        if recipient_id not in users:
            raise ConversationUnavailableError()

        now_utc = datetime.now(UTC)
        conversation_id, created = await self._repo.get_or_create_dm(
            caller_id=current_user_id,
            partner_id=recipient_id,
            low_id=low_id,
            high_id=high_id,
            now_utc=now_utc,
        )
        await self._session.commit()

        summary = await self._repo.get_conversation_for_member(
            conversation_id=conversation_id,
            user_id=current_user_id,
        )
        if summary is None:
            raise ConversationUnavailableError()
        return OpenDmResult(conversation=summary, created=created)

    async def get_conversation(
        self,
        *,
        current_user_id: UUID,
        raw_conversation_id: str,
    ) -> ConversationSummary:
        conversation_id = parse_identifier(raw_conversation_id)
        summary = await self._repo.get_conversation_for_member(
            conversation_id=conversation_id,
            user_id=current_user_id,
        )
        if summary is None:
            raise ConversationUnavailableError()
        return summary

    async def require_participant(
        self,
        *,
        current_user_id: UUID,
        raw_conversation_id: str,
    ) -> UUID:
        conversation_id = parse_identifier(raw_conversation_id)
        if not await self._repo.is_member(
            conversation_id=conversation_id,
            user_id=current_user_id,
        ):
            raise ConversationUnavailableError()
        return conversation_id

    async def get_participant_summaries_for_message(
        self,
        *,
        conversation_id: UUID,
        latest_message_body: str,
        latest_message_sender_id: UUID,
        latest_message_created_at: datetime,
    ) -> list[tuple[UUID, ConversationSummary]]:
        return await self._repo.get_participant_summaries_for_message(
            conversation_id=conversation_id,
            latest_message_body=latest_message_body,
            latest_message_sender_id=latest_message_sender_id,
            latest_message_created_at=latest_message_created_at,
        )
