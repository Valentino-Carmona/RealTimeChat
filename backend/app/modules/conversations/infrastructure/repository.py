from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounts.domain.entities import (
    MAX_DIRECTORY_RESULTS,
    DirectoryUserEntry,
    NormalizedDirectoryQuery,
)
from app.modules.conversations.application.cursor import encode_sidebar_cursor
from app.modules.conversations.domain.entities import (
    ClearConversationResult,
    CombinedSearchResult,
    ConversationPage,
    ConversationSummary,
    HideConversationResult,
    ParticipantVisibility,
    ReadStateResult,
    SidebarFilter,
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
    ) -> tuple[UUID, bool, bool]:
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

        unhidden = False
        if not created:
            existing_hidden_stmt = (
                select(ConversationMemberModel.is_hidden)
                .where(
                    ConversationMemberModel.conversation_id == conversation_id,
                    ConversationMemberModel.user_id == caller_id,
                )
                .with_for_update()
            )
            existing_hidden = (
                await self._session.execute(existing_hidden_stmt)
            ).scalar_one_or_none()
            unhidden = bool(existing_hidden)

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
                        ),
                        "is_hidden": False,
                    },
                )
            else:
                member_stmt = member_insert.on_conflict_do_nothing(
                    index_elements=["conversation_id", "user_id"]
                )
            await self._session.execute(member_stmt)

        return conversation_id, created, unhidden

    async def list_visible_dms(
        self,
        *,
        user_id: UUID,
        sidebar_filter: SidebarFilter = "all",
        limit: int = DEFAULT_SIDEBAR_PAGE_SIZE,
        cursor: tuple[datetime, UUID] | None = None,
    ) -> ConversationPage:
        if sidebar_filter == "groups":
            return ConversationPage(items=[], has_more=False, next_cursor=None)

        effective_limit = min(max(1, limit), MAX_VISIBLE_DMS_LIMIT)
        params: dict[str, object] = {
            "user_id": user_id,
            "fetch_limit": effective_limit + 1,
        }
        filter_clause = (
            "\n              AND COALESCE(unread.unread_count, 0) > 0"
            if sidebar_filter == "unread"
            else ""
        )
        cursor_clause = ""
        if cursor is not None:
            cursor_ts, cursor_id = cursor
            params["cursor_ts"] = cursor_ts
            params["cursor_id"] = cursor_id
            cursor_clause = """
              AND (
                  COALESCE(
                      NULLIF(
                          GREATEST(
                              COALESCE(c.last_message_at, '-infinity'::timestamptz),
                              COALESCE(cm.last_isolated_message_at, '-infinity'::timestamptz)
                          ),
                          '-infinity'::timestamptz
                      ),
                      c.created_at
                  ) < :cursor_ts
                  OR (
                      COALESCE(
                          NULLIF(
                              GREATEST(
                                  COALESCE(c.last_message_at, '-infinity'::timestamptz),
                                  COALESCE(cm.last_isolated_message_at, '-infinity'::timestamptz)
                              ),
                              '-infinity'::timestamptz
                          ),
                          c.created_at
                      ) = :cursor_ts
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
                NULLIF(
                    GREATEST(
                        COALESCE(c.last_message_at, '-infinity'::timestamptz),
                        COALESCE(cm.last_isolated_message_at, '-infinity'::timestamptz)
                    ),
                    '-infinity'::timestamptz
                ) AS last_message_at,
                COALESCE(
                    NULLIF(
                        GREATEST(
                            COALESCE(c.last_message_at, '-infinity'::timestamptz),
                            COALESCE(cm.last_isolated_message_at, '-infinity'::timestamptz)
                        ),
                        '-infinity'::timestamptz
                    ),
                    c.created_at
                ) AS effective_activity_at,
                cm.last_read_seq AS last_read_seq,
                cm.is_hidden AS is_hidden,
                EXISTS (
                    SELECT 1
                    FROM user_blocks ub
                    WHERE ub.blocker_user_id = :user_id
                      AND ub.blocked_user_id = u.id
                ) AS is_blocked_by_me,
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
                  AND (m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :user_id)
                  AND (
                      cm.cleared_at IS NULL
                      OR (m.created_at, m.seq) > (cm.cleared_at, COALESCE(cm.cleared_before_seq, 0))
                  )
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
                  AND (m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :user_id)
                  AND (
                      cm.cleared_at IS NULL
                      OR (m.created_at, m.seq) > (cm.cleared_at, COALESCE(cm.cleared_before_seq, 0))
                  )
            ) unread ON TRUE
            WHERE c.type = 'dm'
              AND cm.is_hidden = FALSE
              AND (
                  cm.opened_at IS NOT NULL
                  OR c.last_message_at IS NOT NULL
                  OR cm.last_isolated_message_at IS NOT NULL
              )
              {filter_clause}
              {cursor_clause}
            ORDER BY COALESCE(
                NULLIF(
                    GREATEST(
                        COALESCE(c.last_message_at, '-infinity'::timestamptz),
                        COALESCE(cm.last_isolated_message_at, '-infinity'::timestamptz)
                    ),
                    '-infinity'::timestamptz
                ),
                c.created_at
            ) DESC, c.id ASC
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
                is_hidden=bool(row.is_hidden),
                is_blocked_by_me=bool(row.is_blocked_by_me),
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
                NULLIF(
                    GREATEST(
                        COALESCE(c.last_message_at, '-infinity'::timestamptz),
                        COALESCE(cm.last_isolated_message_at, '-infinity'::timestamptz)
                    ),
                    '-infinity'::timestamptz
                ) AS last_message_at,
                COALESCE(
                    NULLIF(
                        GREATEST(
                            COALESCE(c.last_message_at, '-infinity'::timestamptz),
                            COALESCE(cm.last_isolated_message_at, '-infinity'::timestamptz)
                        ),
                        '-infinity'::timestamptz
                    ),
                    c.created_at
                ) AS effective_activity_at,
                cm.last_read_seq AS last_read_seq,
                cm.is_hidden AS is_hidden,
                EXISTS (
                    SELECT 1
                    FROM user_blocks ub
                    WHERE ub.blocker_user_id = :user_id
                      AND ub.blocked_user_id = u.id
                ) AS is_blocked_by_me,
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
                  AND (m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :user_id)
                  AND (
                      cm.cleared_at IS NULL
                      OR (m.created_at, m.seq) > (cm.cleared_at, COALESCE(cm.cleared_before_seq, 0))
                  )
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
                  AND (m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :user_id)
                  AND (
                      cm.cleared_at IS NULL
                      OR (m.created_at, m.seq) > (cm.cleared_at, COALESCE(cm.cleared_before_seq, 0))
                  )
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
            is_hidden=bool(row.is_hidden),
            is_blocked_by_me=bool(row.is_blocked_by_me),
        )

    async def get_participant_visibility(
        self,
        *,
        conversation_id: UUID,
        user_id: UUID,
    ) -> ParticipantVisibility | None:
        stmt = select(
            ConversationMemberModel.conversation_id,
            ConversationMemberModel.cleared_at,
            ConversationMemberModel.cleared_before_seq,
        ).where(
            ConversationMemberModel.conversation_id == conversation_id,
            ConversationMemberModel.user_id == user_id,
        )
        row = (await self._session.execute(stmt)).one_or_none()
        if row is None:
            return None
        return ParticipantVisibility(
            conversation_id=row.conversation_id,
            cleared_at=row.cleared_at,
            cleared_before_seq=row.cleared_before_seq,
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
                NULLIF(
                    GREATEST(
                        COALESCE(c.last_message_at, '-infinity'::timestamptz),
                        COALESCE(cm.last_isolated_message_at, '-infinity'::timestamptz)
                    ),
                    '-infinity'::timestamptz
                ) AS last_message_at,
                cm.last_read_seq AS last_read_seq,
                cm.is_hidden AS is_hidden,
                EXISTS (
                    SELECT 1
                    FROM user_blocks ub
                    WHERE ub.blocker_user_id = cm.user_id
                      AND ub.blocked_user_id = u.id
                ) AS is_blocked_by_me,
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
                  AND (m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = cm.user_id)
                  AND (
                      cm.cleared_at IS NULL
                      OR (m.created_at, m.seq) > (cm.cleared_at, COALESCE(cm.cleared_before_seq, 0))
                  )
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
                is_hidden=bool(row.is_hidden),
                is_blocked_by_me=bool(row.is_blocked_by_me),
            )
            results.append((row.viewer_id, summary))
        return results

    async def mark_conversation_read(
        self,
        *,
        conversation_id: UUID,
        user_id: UUID,
        requested_seq: int | None,
        now_utc: datetime,
    ) -> ReadStateResult | None:
        member_stmt = (
            select(
                ConversationMemberModel.last_read_seq,
                ConversationMemberModel.last_read_at,
                ConversationMemberModel.cleared_at,
                ConversationMemberModel.cleared_before_seq,
            )
            .where(
                ConversationMemberModel.conversation_id == conversation_id,
                ConversationMemberModel.user_id == user_id,
            )
            .with_for_update()
        )
        member_row = (await self._session.execute(member_stmt)).one_or_none()
        if member_row is None:
            return None

        prev_seq: int | None = member_row.last_read_seq
        prev_read_at: datetime | None = member_row.last_read_at
        cleared_at: datetime | None = member_row.cleared_at
        cleared_before_seq: int = (
            int(member_row.cleared_before_seq) if member_row.cleared_before_seq is not None else 0
        )

        max_seq_stmt = text(
            "SELECT COALESCE(MAX(seq), 0) AS max_seq FROM messages "
            "WHERE conversation_id = :conversation_id "
            "AND (visible_only_to_user_id IS NULL OR visible_only_to_user_id = :user_id)"
        )
        max_seq = int(
            (
                await self._session.execute(
                    max_seq_stmt, {"conversation_id": conversation_id, "user_id": user_id}
                )
            ).scalar_one()
        )
        effective_seq = max_seq if requested_seq is None else min(requested_seq, max_seq)

        new_seq = prev_seq
        new_read_at = prev_read_at
        advanced = False

        if max_seq > 0 and effective_seq > 0:
            prev_coalesced = prev_seq if prev_seq is not None else 0
            if effective_seq > prev_coalesced:
                update_stmt = text(
                    """
                    UPDATE conversation_members
                    SET last_read_seq = GREATEST(COALESCE(last_read_seq, 0), :effective_seq),
                        last_read_at = CASE
                            WHEN COALESCE(last_read_seq, 0) < :effective_seq
                                THEN GREATEST(:now_utc, joined_at)
                            ELSE last_read_at
                        END
                    WHERE conversation_id = :conversation_id
                      AND user_id = :user_id
                    RETURNING last_read_seq, last_read_at
                    """
                )
                updated = (
                    await self._session.execute(
                        update_stmt,
                        {
                            "effective_seq": effective_seq,
                            "now_utc": now_utc,
                            "conversation_id": conversation_id,
                            "user_id": user_id,
                        },
                    )
                ).one()
                new_seq = int(updated.last_read_seq) if updated.last_read_seq is not None else None
                new_read_at = updated.last_read_at
                advanced = True

        unread_stmt = text(
            """
            SELECT
                COUNT(*)::bigint AS unread_count,
                MIN(m.seq) AS first_unread_seq
            FROM messages m
            WHERE m.conversation_id = :conversation_id
              AND m.sender_id <> :user_id
              AND m.seq > :cursor_seq
              AND (m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :user_id)
              AND (
                  CAST(:cleared_at AS TIMESTAMPTZ) IS NULL
                  OR (m.created_at, m.seq) > (CAST(:cleared_at AS TIMESTAMPTZ), :cleared_before_seq)
              )
            """
        )
        unread_row = (
            await self._session.execute(
                unread_stmt,
                {
                    "conversation_id": conversation_id,
                    "user_id": user_id,
                    "cursor_seq": new_seq if new_seq is not None else 0,
                    "cleared_at": cleared_at,
                    "cleared_before_seq": cleared_before_seq,
                },
            )
        ).one()
        return ReadStateResult(
            conversation_id=conversation_id,
            last_read_seq=new_seq,
            unread_count=int(unread_row.unread_count),
            first_unread_seq=unread_row.first_unread_seq,
            last_read_at=new_read_at,
            advanced=advanced,
        )

    async def hide_conversation(
        self,
        *,
        conversation_id: UUID,
        user_id: UUID,
    ) -> HideConversationResult | None:
        member_stmt = (
            select(ConversationMemberModel.is_hidden)
            .where(
                ConversationMemberModel.conversation_id == conversation_id,
                ConversationMemberModel.user_id == user_id,
            )
            .with_for_update()
        )
        row = (await self._session.execute(member_stmt)).one_or_none()
        if row is None:
            return None

        changed = not bool(row.is_hidden)
        if changed:
            await self._session.execute(
                text(
                    "UPDATE conversation_members SET is_hidden = TRUE "
                    "WHERE conversation_id = :conversation_id AND user_id = :user_id"
                ),
                {"conversation_id": conversation_id, "user_id": user_id},
            )

        return HideConversationResult(
            conversation_id=conversation_id,
            is_hidden=True,
            changed=changed,
        )

    async def clear_conversation(
        self,
        *,
        conversation_id: UUID,
        user_id: UUID,
        now_utc: datetime,
    ) -> ClearConversationResult | None:
        # Lock conversation row first (matching send_message) to avoid deadlocks
        # and serialize clear cutoffs against concurrent message inserts.
        conv_stmt = (
            select(ConversationModel.id)
            .where(
                ConversationModel.id == conversation_id,
                ConversationModel.type == "dm",
            )
            .with_for_update()
        )
        if (await self._session.execute(conv_stmt)).scalar_one_or_none() is None:
            return None

        member_stmt = (
            select(
                ConversationMemberModel.joined_at,
                ConversationMemberModel.last_read_seq,
                ConversationMemberModel.last_read_at,
                ConversationMemberModel.cleared_at,
                ConversationMemberModel.cleared_before_seq,
            )
            .where(
                ConversationMemberModel.conversation_id == conversation_id,
                ConversationMemberModel.user_id == user_id,
            )
            .with_for_update()
        )
        member_row = (await self._session.execute(member_stmt)).one_or_none()
        if member_row is None:
            return None

        ceiling_stmt = text(
            """
            SELECT
                COALESCE(MAX(seq), 0)::bigint AS max_seq,
                MAX(created_at) AS max_created_at
            FROM messages
            WHERE conversation_id = :conversation_id
              AND (visible_only_to_user_id IS NULL OR visible_only_to_user_id = :user_id)
            """
        )
        ceiling = (
            await self._session.execute(
                ceiling_stmt, {"conversation_id": conversation_id, "user_id": user_id}
            )
        ).one()
        max_seq = int(ceiling.max_seq)
        max_created_at: datetime | None = ceiling.max_created_at

        prev_cleared_at: datetime | None = member_row.cleared_at
        prev_cleared_seq: int = (
            int(member_row.cleared_before_seq) if member_row.cleared_before_seq is not None else 0
        )

        effective_cleared_at = max(
            v for v in (prev_cleared_at, now_utc, max_created_at) if v is not None
        )
        effective_cleared_seq = max(prev_cleared_seq, max_seq)

        update_stmt = text(
            """
            UPDATE conversation_members
            SET cleared_at = :effective_cleared_at,
                cleared_before_seq = :effective_cleared_seq,
                last_read_seq = CASE
                    WHEN :max_seq > 0 THEN GREATEST(COALESCE(last_read_seq, 0), :max_seq)
                    ELSE last_read_seq
                END,
                last_read_at = CASE
                    WHEN :max_seq > 0 AND COALESCE(last_read_seq, 0) < :max_seq
                        THEN GREATEST(:now_utc, joined_at)
                    ELSE last_read_at
                END
            WHERE conversation_id = :conversation_id
              AND user_id = :user_id
            RETURNING cleared_at, cleared_before_seq, last_read_seq
            """
        )
        updated = (
            await self._session.execute(
                update_stmt,
                {
                    "effective_cleared_at": effective_cleared_at,
                    "effective_cleared_seq": effective_cleared_seq,
                    "max_seq": max_seq,
                    "now_utc": now_utc,
                    "conversation_id": conversation_id,
                    "user_id": user_id,
                },
            )
        ).one()
        return ClearConversationResult(
            conversation_id=conversation_id,
            cleared_at=updated.cleared_at,
            cleared_before_seq=int(updated.cleared_before_seq),
            last_read_seq=(
                int(updated.last_read_seq) if updated.last_read_seq is not None else None
            ),
            unread_count=0,
        )

    async def search_combined(
        self,
        *,
        user_id: UUID,
        normalized: NormalizedDirectoryQuery,
        limit: int = MAX_DIRECTORY_RESULTS,
    ) -> CombinedSearchResult:
        effective_limit = min(max(1, limit), MAX_DIRECTORY_RESULTS)
        params: dict[str, object] = {
            "user_id": user_id,
            "like_pattern": normalized.like_pattern,
            "limit": effective_limit,
        }
        if normalized.username_only:
            match_clause = "u.username_normalized LIKE :like_pattern ESCAPE '\\'"
        else:
            match_clause = (
                "(u.username_normalized LIKE :like_pattern ESCAPE '\\' "
                "OR lower(u.display_name) LIKE :like_pattern ESCAPE '\\')"
            )

        conv_stmt = text(
            f"""
            SELECT
                c.id AS conversation_id,
                c.type AS conversation_type,
                c.created_at AS created_at,
                NULLIF(
                    GREATEST(
                        COALESCE(c.last_message_at, '-infinity'::timestamptz),
                        COALESCE(cm.last_isolated_message_at, '-infinity'::timestamptz)
                    ),
                    '-infinity'::timestamptz
                ) AS last_message_at,
                COALESCE(
                    NULLIF(
                        GREATEST(
                            COALESCE(c.last_message_at, '-infinity'::timestamptz),
                            COALESCE(cm.last_isolated_message_at, '-infinity'::timestamptz)
                        ),
                        '-infinity'::timestamptz
                    ),
                    c.created_at
                ) AS effective_activity_at,
                cm.last_read_seq AS last_read_seq,
                cm.is_hidden AS is_hidden,
                EXISTS (
                    SELECT 1
                    FROM user_blocks ub
                    WHERE ub.blocker_user_id = :user_id
                      AND ub.blocked_user_id = u.id
                ) AS is_blocked_by_me,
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
                  AND (m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :user_id)
                  AND (
                      cm.cleared_at IS NULL
                      OR (m.created_at, m.seq) > (cm.cleared_at, COALESCE(cm.cleared_before_seq, 0))
                  )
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
                  AND (m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :user_id)
                  AND (
                      cm.cleared_at IS NULL
                      OR (m.created_at, m.seq) > (cm.cleared_at, COALESCE(cm.cleared_before_seq, 0))
                  )
            ) unread ON TRUE
            WHERE c.type = 'dm'
              AND cm.is_hidden = FALSE
              AND (
                  cm.opened_at IS NOT NULL
                  OR c.last_message_at IS NOT NULL
                  OR cm.last_isolated_message_at IS NOT NULL
              )
              AND {match_clause}
            ORDER BY COALESCE(
                NULLIF(
                    GREATEST(
                        COALESCE(c.last_message_at, '-infinity'::timestamptz),
                        COALESCE(cm.last_isolated_message_at, '-infinity'::timestamptz)
                    ),
                    '-infinity'::timestamptz
                ),
                c.created_at
            ) DESC, c.id ASC
            LIMIT :limit
            """
        )
        conv_rows = (await self._session.execute(conv_stmt, params)).all()
        conversations = [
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
                is_hidden=bool(row.is_hidden),
                is_blocked_by_me=bool(row.is_blocked_by_me),
            )
            for row in conv_rows
        ]

        users_stmt = text(
            f"""
            SELECT
                u.id AS id,
                u.display_name AS display_name,
                u.username AS username
            FROM users u
            WHERE u.id <> :user_id
              AND {match_clause}
              AND NOT EXISTS (
                  SELECT 1
                  FROM conversations c
                  JOIN conversation_members cm
                    ON cm.conversation_id = c.id
                   AND cm.user_id = :user_id
                  WHERE c.type = 'dm'
                    AND (
                        (c.dm_user_low_id = :user_id AND c.dm_user_high_id = u.id)
                        OR (c.dm_user_high_id = :user_id AND c.dm_user_low_id = u.id)
                    )
                    AND cm.is_hidden = FALSE
                    AND (
                        cm.opened_at IS NOT NULL
                        OR c.last_message_at IS NOT NULL
                        OR cm.last_isolated_message_at IS NOT NULL
                    )
              )
            ORDER BY lower(u.display_name) ASC, u.username_normalized ASC, u.id ASC
            LIMIT :limit
            """
        )
        user_rows = (await self._session.execute(users_stmt, params)).all()
        users = [
            DirectoryUserEntry(
                id=row.id,
                display_name=row.display_name,
                username=row.username,
            )
            for row in user_rows
        ]
        return CombinedSearchResult(conversations=conversations, users=users)
