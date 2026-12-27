from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounts.domain.entities import DirectoryUserEntry
from app.modules.conversations.application.cursor import encode_sidebar_cursor
from app.modules.conversations.domain.entities import (
    ConversationPage,
    ConversationSummary,
    format_message_preview,
)
from app.modules.conversations.infrastructure.models import (
    ConversationMemberModel,
    ConversationModel,
)

DEFAULT_SIDEBAR_PAGE_SIZE = 50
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
        limit: int = DEFAULT_SIDEBAR_PAGE_SIZE,
        cursor: tuple[datetime, UUID] | None = None,
    ) -> ConversationPage:
        effective_limit = min(max(1, limit), MAX_VISIBLE_DMS_LIMIT)
        params: dict[str, object] = {
            "user_id": user_id,
            "fetch_limit": effective_limit + 1,
        }
        cursor_clause = ""
        if cursor is not None:
            cursor_ts, cursor_id = cursor
            params["cursor_ts"] = cursor_ts
            params["cursor_id"] = cursor_id
            cursor_clause = """
              AND (
                  COALESCE(c.last_message_at, c.created_at) < :cursor_ts
                  OR (
                      COALESCE(c.last_message_at, c.created_at) = :cursor_ts
                      AND c.id > :cursor_id
                  )
              )
            """
        stmt = text(
            f"""
            SELECT
                c.id AS conversation_id,
                c.type AS conversation_type,
                c.created_at AS created_at,
                c.last_message_at AS last_message_at,
                COALESCE(c.last_message_at, c.created_at) AS effective_activity_at,
                cm.last_read_seq AS last_read_seq,
                u.id AS partner_id,
                u.display_name AS partner_display_name,
                u.username AS partner_username,
                latest.body AS last_message_body,
                latest.sender_id AS last_message_sender_id,
                COALESCE(unread.unread_count, 0) AS unread_count,
                unread.first_unread_seq AS first_unread_seq
            FROM conversations c
            JOIN conversation_members cm
              ON cm.conversation_id = c.id
             AND cm.user_id = :user_id
            JOIN users u
              ON u.id = CASE
                  WHEN c.dm_user_low_id = :user_id THEN c.dm_user_high_id
                  ELSE c.dm_user_low_id
              END
            LEFT JOIN LATERAL (
                SELECT m.body, m.sender_id
                FROM messages m
                WHERE m.conversation_id = c.id
                ORDER BY m.created_at DESC, m.seq DESC
                LIMIT 1
            ) latest ON TRUE
            LEFT JOIN LATERAL (
                SELECT
                    COUNT(*)::bigint AS unread_count,
                    MIN(m.seq) AS first_unread_seq
                FROM messages m
                WHERE m.conversation_id = c.id
                  AND m.sender_id <> :user_id
                  AND m.seq > COALESCE(cm.last_read_seq, 0)
            ) unread ON TRUE
            WHERE c.type = 'dm'
              AND (cm.opened_at IS NOT NULL OR c.last_message_at IS NOT NULL)
              {cursor_clause}
            ORDER BY COALESCE(c.last_message_at, c.created_at) DESC, c.id ASC
            LIMIT :fetch_limit
            """
        )
        rows = (await self._session.execute(stmt, params)).all()
        has_more = len(rows) > effective_limit
        page_rows = rows[:effective_limit]
        items = [
            ConversationSummary(
                id=row.conversation_id,
                type="dm",
                title=row.partner_display_name,
                partner=DirectoryUserEntry(
                    id=row.partner_id,
                    display_name=row.partner_display_name,
                    username=row.partner_username,
                ),
                created_at=row.created_at,
                last_message_at=row.last_message_at,
                effective_activity_at=row.effective_activity_at,
                last_message_preview=format_message_preview(row.last_message_body),
                last_message_sender_id=row.last_message_sender_id,
                unread_count=int(row.unread_count),
                first_unread_seq=row.first_unread_seq,
                last_read_seq=row.last_read_seq,
            )
            for row in page_rows
        ]
        next_cursor = (
            encode_sidebar_cursor(items[-1].resolved_effective_activity_at, items[-1].id)
            if has_more and items
            else None
        )
        return ConversationPage(items=items, has_more=has_more, next_cursor=next_cursor)

    async def get_conversation_for_member(
        self,
        *,
        conversation_id: UUID,
        user_id: UUID,
    ) -> ConversationSummary | None:
        stmt = text(
            """
            SELECT
                c.id AS conversation_id,
                c.type AS conversation_type,
                c.created_at AS created_at,
                c.last_message_at AS last_message_at,
                COALESCE(c.last_message_at, c.created_at) AS effective_activity_at,
                cm.last_read_seq AS last_read_seq,
                u.id AS partner_id,
                u.display_name AS partner_display_name,
                u.username AS partner_username,
                latest.body AS last_message_body,
                latest.sender_id AS last_message_sender_id,
                COALESCE(unread.unread_count, 0) AS unread_count,
                unread.first_unread_seq AS first_unread_seq
            FROM conversations c
            JOIN conversation_members cm
              ON cm.conversation_id = c.id
             AND cm.user_id = :user_id
            JOIN users u
              ON u.id = CASE
                  WHEN c.dm_user_low_id = :user_id THEN c.dm_user_high_id
                  ELSE c.dm_user_low_id
              END
            LEFT JOIN LATERAL (
                SELECT m.body, m.sender_id
                FROM messages m
                WHERE m.conversation_id = c.id
                ORDER BY m.created_at DESC, m.seq DESC
                LIMIT 1
            ) latest ON TRUE
            LEFT JOIN LATERAL (
                SELECT
                    COUNT(*)::bigint AS unread_count,
                    MIN(m.seq) AS first_unread_seq
                FROM messages m
                WHERE m.conversation_id = c.id
                  AND m.sender_id <> :user_id
                  AND m.seq > COALESCE(cm.last_read_seq, 0)
            ) unread ON TRUE
            WHERE c.id = :conversation_id
              AND c.type = 'dm'
            """
        )
        row = (
            await self._session.execute(
                stmt, {"conversation_id": conversation_id, "user_id": user_id}
            )
        ).one_or_none()
        if row is None:
            return None
        return ConversationSummary(
            id=row.conversation_id,
            type="dm",
            title=row.partner_display_name,
            partner=DirectoryUserEntry(
                id=row.partner_id,
                display_name=row.partner_display_name,
                username=row.partner_username,
            ),
            created_at=row.created_at,
            last_message_at=row.last_message_at,
            effective_activity_at=row.effective_activity_at,
            last_message_preview=format_message_preview(row.last_message_body),
            last_message_sender_id=row.last_message_sender_id,
            unread_count=int(row.unread_count),
            first_unread_seq=row.first_unread_seq,
            last_read_seq=row.last_read_seq,
        )

    async def is_member(self, *, conversation_id: UUID, user_id: UUID) -> bool:
        stmt = select(ConversationMemberModel.conversation_id).where(
            ConversationMemberModel.conversation_id == conversation_id,
            ConversationMemberModel.user_id == user_id,
        )
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None

    async def get_participant_summaries_for_message(
        self,
        *,
        conversation_id: UUID,
        latest_message_body: str,
        latest_message_sender_id: UUID,
        latest_message_created_at: datetime,
    ) -> list[tuple[UUID, ConversationSummary]]:
        """Return authoritative per-participant ConversationSummary rows for WS push.

        Uses raw SQL against the messages table to avoid importing the messaging module
        and preserve the acyclic DAG (messaging -> conversations -> realtime -> accounts).
        """
        preview = format_message_preview(latest_message_body)
        stmt = text(
            """
            SELECT
                cm.user_id AS viewer_id,
                c.id AS conversation_id,
                c.type AS conversation_type,
                c.created_at AS created_at,
                c.last_message_at AS last_message_at,
                cm.last_read_seq AS last_read_seq,
                u.id AS partner_id,
                u.display_name AS partner_display_name,
                u.username AS partner_username,
                COALESCE(unread.unread_count, 0) AS unread_count,
                unread.first_unread_seq AS first_unread_seq
            FROM conversation_members cm
            JOIN conversations c ON c.id = cm.conversation_id
            JOIN users u ON u.id = CASE
                WHEN c.dm_user_low_id = cm.user_id THEN c.dm_user_high_id
                ELSE c.dm_user_low_id
            END
            LEFT JOIN LATERAL (
                SELECT
                    COUNT(*)::bigint AS unread_count,
                    MIN(m.seq) AS first_unread_seq
                FROM messages m
                WHERE m.conversation_id = c.id
                  AND m.sender_id <> cm.user_id
                  AND m.seq > COALESCE(cm.last_read_seq, 0)
            ) unread ON TRUE
            WHERE cm.conversation_id = :conversation_id
              AND c.type = 'dm'
            """
        )
        rows = (await self._session.execute(stmt, {"conversation_id": conversation_id})).all()
        results: list[tuple[UUID, ConversationSummary]] = []
        for row in rows:
            effective_activity_at = (
                row.last_message_at
                if row.last_message_at is not None
                else latest_message_created_at
            )
            summary = ConversationSummary(
                id=row.conversation_id,
                type="dm",
                title=row.partner_display_name,
                partner=DirectoryUserEntry(
                    id=row.partner_id,
                    display_name=row.partner_display_name,
                    username=row.partner_username,
                ),
                created_at=row.created_at,
                last_message_at=row.last_message_at,
                effective_activity_at=effective_activity_at,
                last_message_preview=preview,
                last_message_sender_id=latest_message_sender_id,
                unread_count=int(row.unread_count),
                first_unread_seq=row.first_unread_seq,
                last_read_seq=row.last_read_seq,
            )
            results.append((row.viewer_id, summary))
        return results
