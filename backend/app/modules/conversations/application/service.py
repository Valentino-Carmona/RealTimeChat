from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounts.infrastructure.repository import AccountsRepository
from app.modules.conversations.domain.entities import (
    ConversationSummary,
    OpenDmResult,
    canonical_dm_pair,
    parse_identifier,
)
from app.modules.conversations.domain.errors import ConversationUnavailableError
from app.modules.conversations.infrastructure.repository import (
    MAX_VISIBLE_DMS_LIMIT,
    ConversationsRepository,
)


class ConversationsService:
    def __init__(self, *, session: AsyncSession) -> None:
        self._session = session
        self._repo = ConversationsRepository(session)
        self._accounts_repo = AccountsRepository(session)

    async def list_visible_dms(
        self,
        *,
        current_user_id: UUID,
        limit: int = MAX_VISIBLE_DMS_LIMIT,
    ) -> list[ConversationSummary]:
        return await self._repo.list_visible_dms(user_id=current_user_id, limit=limit)

    async def open_or_create_dm(
        self,
        *,
        current_user_id: UUID,
        raw_recipient_id: str,
    ) -> OpenDmResult:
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
