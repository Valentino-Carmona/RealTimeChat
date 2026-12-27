from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounts.infrastructure.models import UserModel
from app.modules.conversations.infrastructure.models import ConversationModel
from app.modules.messaging.domain.entities import MessageRecord
from app.modules.messaging.infrastructure.models import MessageModel


class MessagingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_message_and_touch_conversation(
        self,
        *,
        conversation_id: UUID,
        sender_id: UUID,
        sender_display_name: str,
        body: str,
        created_at: datetime,
    ) -> MessageRecord:
        # Lock the conversation row before inserting so IDENTITY seq and commit order align.
        await self._session.execute(
            select(ConversationModel.id)
            .where(ConversationModel.id == conversation_id)
            .with_for_update()
        )

        model = MessageModel(
            conversation_id=conversation_id,
            sender_id=sender_id,
            body=body,
            created_at=created_at,
        )
        self._session.add(model)
        await self._session.flush()

        await self._session.execute(
            update(ConversationModel)
            .where(ConversationModel.id == conversation_id)
            .values(
                last_message_at=func.greatest(
                    func.coalesce(ConversationModel.last_message_at, created_at),
                    ConversationModel.created_at,
                    created_at,
                )
            )
        )

        return MessageRecord(
            id=model.id,
            seq=model.seq,
            conversation_id=model.conversation_id,
            sender_id=model.sender_id,
            sender_display_name=sender_display_name,
            body=model.body,
            created_at=model.created_at,
        )

    async def list_messages_page(
        self,
        *,
        conversation_id: UUID,
        limit: int,
        before: tuple[datetime, int] | None,
    ) -> tuple[list[MessageRecord], bool]:
        stmt = (
            select(
                MessageModel.id,
                MessageModel.seq,
                MessageModel.conversation_id,
                MessageModel.sender_id,
                UserModel.display_name,
                MessageModel.body,
                MessageModel.created_at,
            )
            .join(UserModel, UserModel.id == MessageModel.sender_id)
            .where(MessageModel.conversation_id == conversation_id)
        )
        if before is not None:
            before_created_at, before_seq = before
            stmt = stmt.where(
                tuple_(MessageModel.created_at, MessageModel.seq) < (before_created_at, before_seq)
            )

        stmt = stmt.order_by(MessageModel.created_at.desc(), MessageModel.seq.desc()).limit(
            limit + 1
        )
        rows = (await self._session.execute(stmt)).all()
        has_more = len(rows) > limit
        page_rows = list(reversed(rows[:limit]))

        items = [
            MessageRecord(
                id=row.id,
                seq=row.seq,
                conversation_id=row.conversation_id,
                sender_id=row.sender_id,
                sender_display_name=row.display_name,
                body=row.body,
                created_at=row.created_at,
            )
            for row in page_rows
        ]
        return items, has_more
