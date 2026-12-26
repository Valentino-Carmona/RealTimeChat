from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import MESSAGE_SEND_USER_RULE, RateLimiter
from app.modules.accounts.domain.errors import RateLimitedError
from app.modules.conversations.application.service import ConversationsService
from app.modules.messaging.application.cursor import (
    decode_message_cursor,
    encode_message_cursor,
)
from app.modules.messaging.domain.entities import MessagePage, MessageRecord
from app.modules.messaging.domain.validators import validate_message_body
from app.modules.messaging.infrastructure.repository import MessagingRepository

logger = logging.getLogger(__name__)


class MessagingService:
    def __init__(
        self,
        *,
        session: AsyncSession,
        rate_limiter: RateLimiter | None = None,
        repo: MessagingRepository | None = None,
        conversations_service: ConversationsService | None = None,
    ) -> None:
        self._session = session
        self._rate_limiter = rate_limiter
        self._repo = repo if repo is not None else MessagingRepository(session)
        self._conversations = (
            conversations_service
            if conversations_service is not None
            else ConversationsService(session=session)
        )

    async def list_messages(
        self,
        *,
        current_user_id: UUID,
        raw_conversation_id: str,
        limit: int = 50,
        before: str | None = None,
    ) -> MessagePage:
        conversation_id = await self._conversations.require_participant(
            current_user_id=current_user_id,
            raw_conversation_id=raw_conversation_id,
        )
        decoded_before = decode_message_cursor(before) if before is not None else None
        items, has_more = await self._repo.list_messages_page(
            conversation_id=conversation_id,
            limit=limit,
            before=decoded_before,
        )
        next_cursor = (
            encode_message_cursor(items[0].created_at, items[0].seq) if has_more and items else None
        )
        return MessagePage(items=items, has_more=has_more, next_cursor=next_cursor)

    async def send_message(
        self,
        *,
        current_user_id: UUID,
        current_user_display_name: str,
        raw_conversation_id: str,
        raw_body: str,
    ) -> MessageRecord:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"msg_send:user:{current_user_id}",
                MESSAGE_SEND_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        conversation_id = await self._conversations.require_participant(
            current_user_id=current_user_id,
            raw_conversation_id=raw_conversation_id,
        )
        body = validate_message_body(raw_body)
        created_at = datetime.now(UTC)

        record = await self._repo.create_message_and_touch_conversation(
            conversation_id=conversation_id,
            sender_id=current_user_id,
            sender_display_name=current_user_display_name,
            body=body,
            created_at=created_at,
        )
        await self._session.commit()

        logger.info(
            "Message sent",
            extra={
                "event": "message_sent",
                "conversation_id": str(conversation_id),
                "message_id": str(record.id),
                "seq": record.seq,
            },
        )
        return record
