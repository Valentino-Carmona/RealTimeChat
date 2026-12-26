from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounts.domain.entities import DirectoryUserEntry
from app.modules.accounts.infrastructure.models import UserModel
from app.modules.conversations.domain.entities import ConversationSummary
from app.modules.conversations.infrastructure.models import (
    ConversationMemberModel,
    ConversationModel,
)


MAX_VISIBLE_DMS_LIMIT = 100


class ConversationsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_or_create_dm(
        self,
        *,
        caller_id: UUID,
        partner_id: UUID,
        low_id: UUID,
        high_id: UUID,
        now_utc: datetime,
    ) -> tuple[UUID, bool]:
        insert_conv_stmt = (
            pg_insert(ConversationModel)
            .values(
                type="dm",
                dm_user_low_id=low_id,
                dm_user_high_id=high_id,
                created_by_user_id=caller_id,
                created_at=now_utc,
                last_message_at=None,
            )
            .on_conflict_do_nothing(index_elements=["dm_user_low_id", "dm_user_high_id"])
            .returning(ConversationModel.id)
        )
        inserted_id = (await self._session.execute(insert_conv_stmt)).scalar_one_or_none()
        if inserted_id is not None:
            conversation_id = inserted_id
            created = True
        else:
            select_conv_stmt = select(ConversationModel.id).where(
                ConversationModel.dm_user_low_id == low_id,
                ConversationModel.dm_user_high_id == high_id,
            )
            existing_id = (await self._session.execute(select_conv_stmt)).scalar_one()
            conversation_id = existing_id
            created = False

        # Upsert member rows in canonical (low_id, high_id) order so concurrent
        # symmetrical A->B and B->A calls never deadlock on opposing row locks.
        for member_id in (low_id, high_id):
            is_caller = member_id == caller_id
            member_insert = pg_insert(ConversationMemberModel).values(
                conversation_id=conversation_id,
                user_id=member_id,
                joined_at=now_utc,
                opened_at=now_utc if is_caller else None,
            )
            if is_caller:
                member_stmt = member_insert.on_conflict_do_update(
                    index_elements=["conversation_id", "user_id"],
                    set_={
                        "opened_at": func.coalesce(
                            ConversationMemberModel.opened_at,
                            func.greatest(
                                member_insert.excluded.opened_at,
                                ConversationMemberModel.joined_at,
                            ),
                        )
                    },
                )
            else:
                member_stmt = member_insert.on_conflict_do_nothing(
                    index_elements=["conversation_id", "user_id"]
                )
            await self._session.execute(member_stmt)

        return conversation_id, created

    async def list_visible_dms(
        self,
        *,
        user_id: UUID,
        limit: int = MAX_VISIBLE_DMS_LIMIT,
    ) -> list[ConversationSummary]:
        effective_limit = min(max(1, limit), MAX_VISIBLE_DMS_LIMIT)
        partner_id_expr = case(
            (ConversationModel.dm_user_low_id == user_id, ConversationModel.dm_user_high_id),
            else_=ConversationModel.dm_user_low_id,
        )
        stmt = (
            select(
                ConversationModel.id,
                ConversationModel.created_at,
                ConversationModel.last_message_at,
                UserModel.id.label("partner_id"),
                UserModel.display_name.label("partner_display_name"),
                UserModel.username.label("partner_username"),
            )
            .join(
                ConversationMemberModel,
                and_(
                    ConversationMemberModel.conversation_id == ConversationModel.id,
                    ConversationMemberModel.user_id == user_id,
                ),
            )
            .join(UserModel, UserModel.id == partner_id_expr)
            .where(
                ConversationModel.type == "dm",
                or_(
                    ConversationMemberModel.opened_at.is_not(None),
                    ConversationModel.last_message_at.is_not(None),
                ),
            )
            .order_by(
                func.lower(UserModel.display_name).asc(),
                UserModel.username_normalized.asc(),
                ConversationModel.id.asc(),
            )
            .limit(effective_limit)
        )
        rows = (await self._session.execute(stmt)).all()
        return [
            ConversationSummary(
                id=row.id,
                type="dm",
                partner=DirectoryUserEntry(
                    id=row.partner_id,
                    display_name=row.partner_display_name,
                    username=row.partner_username,
                ),
                created_at=row.created_at,
                last_message_at=row.last_message_at,
            )
            for row in rows
        ]

    async def get_conversation_for_member(
        self,
        *,
        conversation_id: UUID,
        user_id: UUID,
    ) -> ConversationSummary | None:
        partner_id_expr = case(
            (ConversationModel.dm_user_low_id == user_id, ConversationModel.dm_user_high_id),
            else_=ConversationModel.dm_user_low_id,
        )
        stmt = (
            select(
                ConversationModel.id,
                ConversationModel.created_at,
                ConversationModel.last_message_at,
                UserModel.id.label("partner_id"),
                UserModel.display_name.label("partner_display_name"),
                UserModel.username.label("partner_username"),
            )
            .join(
                ConversationMemberModel,
                and_(
                    ConversationMemberModel.conversation_id == ConversationModel.id,
                    ConversationMemberModel.user_id == user_id,
                ),
            )
            .join(UserModel, UserModel.id == partner_id_expr)
            .where(
                ConversationModel.id == conversation_id,
                ConversationModel.type == "dm",
            )
        )
        row = (await self._session.execute(stmt)).one_or_none()
        if row is None:
            return None
        return ConversationSummary(
            id=row.id,
            type="dm",
            partner=DirectoryUserEntry(
                id=row.partner_id,
                display_name=row.partner_display_name,
                username=row.partner_username,
            ),
            created_at=row.created_at,
            last_message_at=row.last_message_at,
        )

    async def is_member(self, *, conversation_id: UUID, user_id: UUID) -> bool:
        stmt = select(ConversationMemberModel.conversation_id).where(
            ConversationMemberModel.conversation_id == conversation_id,
            ConversationMemberModel.user_id == user_id,
        )
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None
