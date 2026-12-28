from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import Select, func, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounts.infrastructure.models import UserModel
from app.modules.conversations.domain.entities import ParticipantVisibility
from app.modules.conversations.infrastructure.models import (
    ConversationMemberModel,
    ConversationModel,
)
from app.modules.messaging.domain.entities import MessageRecord
from app.modules.messaging.infrastructure.models import MessageModel


def apply_message_visibility_cutoff[*Ts](
    stmt: Select[*Ts],
    visibility: ParticipantVisibility | None,
) -> Select[*Ts]:
    """Apply the authoritative per-user DM clear cutoff to any message query.

    Shared seam for feed pagination and Sprint 5 (US-34) in-conversation search.
    """
    if visibility is None or visibility.cleared_at is None:
        return stmt
    cleared_before_seq = (
        visibility.cleared_before_seq if visibility.cleared_before_seq is not None else 0
    )
    return stmt.where(
        tuple_(MessageModel.created_at, MessageModel.seq)
        > (visibility.cleared_at, cleared_before_seq)
    )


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

        max_cleared_at = (
            await self._session.execute(
                select(func.max(ConversationMemberModel.cleared_at)).where(
                    ConversationMemberModel.conversation_id == conversation_id
                )
            )
        ).scalar_one_or_none()
        candidates = [created_at, datetime.now(UTC)]
        if max_cleared_at is not None:
            candidates.append(max_cleared_at)
        effective_created_at = max(candidates)

        model = MessageModel(
            conversation_id=conversation_id,
            sender_id=sender_id,
            body=body,
            created_at=effective_created_at,
        )
        self._session.add(model)
        await self._session.flush()

        await self._session.execute(
            update(ConversationModel)
            .where(ConversationModel.id == conversation_id)
            .values(
                last_message_at=func.greatest(
                    func.coalesce(ConversationModel.last_message_at, effective_created_at),
                    ConversationModel.created_at,
                    effective_created_at,
                )
            )
        )

        # Automatically un-hide the DM for any participant who hid it (FR-016).
        await self._session.execute(
            update(ConversationMemberModel)
            .where(
                ConversationMemberModel.conversation_id == conversation_id,
                ConversationMemberModel.is_hidden.is_(True),
            )
            .values(is_hidden=False)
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
        visibility: ParticipantVisibility | None = None,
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
        stmt = apply_message_visibility_cutoff(stmt, visibility)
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
