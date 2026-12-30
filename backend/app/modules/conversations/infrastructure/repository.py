from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import case, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounts.domain.entities import (
    MAX_DIRECTORY_RESULTS,
    DirectoryUserEntry,
    NormalizedDirectoryQuery,
)
from app.modules.conversations.domain.cursor import encode_sidebar_cursor
from app.modules.conversations.domain.entities import (
    GROUP_MAX_MEMBERS,
    ClearConversationResult,
    CombinedSearchResult,
    ConversationPage,
    ConversationSummary,
    GroupDetail,
    GroupMemberEntry,
    GroupRole,
    HideConversationResult,
    ParticipantVisibility,
    PartnerPresence,
    ReadStateResult,
    SidebarFilter,
    VisibilityInterval,
    format_message_preview,
    format_system_notice_text,
)
from app.modules.conversations.infrastructure.models import (
    ConversationMemberModel,
    ConversationModel,
    GroupMembershipIntervalModel,
)

DEFAULT_SIDEBAR_PAGE_SIZE = 50
MAX_VISIBLE_DMS_LIMIT = 100

_LAST_MESSAGE_AT_EXPR = """CASE
                    WHEN c.type = 'group' AND cm.status <> 'active'
                        THEN cm.departed_last_activity_at
                    ELSE NULLIF(
                        GREATEST(
                            COALESCE(c.last_message_at, '-infinity'::timestamptz),
                            COALESCE(cm.last_isolated_message_at, '-infinity'::timestamptz)
                        ),
                        '-infinity'::timestamptz
                    )
                END"""

_EFFECTIVE_ACTIVITY_AT_EXPR = f"""COALESCE(
                    {_LAST_MESSAGE_AT_EXPR},
                    c.created_at
                )"""


def _is_blocked_by_me_sql(viewer_expr: str) -> str:
    return f"""CASE WHEN c.type = 'dm' THEN EXISTS (
                    SELECT 1
                    FROM user_blocks ub
                    WHERE ub.blocker_user_id = {viewer_expr}
                      AND ub.blocked_user_id = u.id
                ) ELSE FALSE END"""


def _can_modify_messages_sql(viewer_expr: str) -> str:
    return f"""CASE WHEN c.type = 'dm' THEN NOT EXISTS (
                    SELECT 1
                    FROM user_blocks ub
                    WHERE (ub.blocker_user_id = {viewer_expr} AND ub.blocked_user_id = u.id)
                       OR (ub.blocker_user_id = u.id AND ub.blocked_user_id = {viewer_expr})
                ) ELSE (cm.status = 'active') END"""


def _resolve_last_message_preview(
    body: str | None,
    is_deleted: bool,
    *,
    kind: str | None = None,
    notice_type: str | None = None,
    actor_display_name: str | None = None,
    target_display_name: str | None = None,
    new_group_name: str | None = None,
    actor_user_id: UUID | None = None,
    target_user_id: UUID | None = None,
) -> str | None:
    if is_deleted:
        return "This message was deleted"
    if kind == "system_notice":
        return format_system_notice_text(
            notice_type=notice_type,
            actor_display_name=actor_display_name or "",
            target_display_name=target_display_name,
            new_group_name=new_group_name,
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
            fallback_body=body or "",
        )
    return format_message_preview(body)


def _visible_message_sql(viewer_expr: str) -> str:
    return f"(m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = {viewer_expr})"


def _joined_cutoff_sql(viewer_expr: str) -> str:
    return f"""(c.type <> 'group' OR EXISTS (
                    SELECT 1
                    FROM group_membership_intervals gmi
                    WHERE gmi.conversation_id = m.conversation_id
                      AND gmi.user_id = {viewer_expr}
                      AND gmi.is_discarded = FALSE
                      AND m.seq > gmi.start_seq
                      AND m.created_at >= gmi.start_at
                      AND (gmi.end_seq IS NULL OR m.seq <= gmi.end_seq)
                ))"""


def _row_to_conversation_summary(r: Any) -> ConversationSummary:
    conv_type: str = r.conversation_type
    partner: DirectoryUserEntry | None = None
    title: str
    group_description: str | None = None
    active_member_count: int | None = None
    viewer_role: GroupRole | None = None
    membership_status = None
    partner_presence: PartnerPresence | None = None
    if conv_type == "dm":
        partner = DirectoryUserEntry(
            id=r.partner_id,
            display_name=r.partner_display_name,
            username=r.partner_username,
        )
        title = r.partner_display_name
        if bool(r.can_modify_messages):
            partner_presence = PartnerPresence(
                is_online=False,
                last_seen_at=r.partner_last_seen_at,
            )
    else:
        title = r.group_name or "Group"
        group_description = r.group_description
        active_member_count = (
            int(r.active_member_count) if r.active_member_count is not None else None
        )
        viewer_role = r.viewer_role
        membership_status = r.membership_status
    last_kind = r.last_message_kind
    return ConversationSummary(
        id=r.conversation_id,
        type="dm" if conv_type == "dm" else "group",
        title=title,
        partner=partner,
        created_at=r.created_at,
        last_message_at=r.last_message_at,
        effective_activity_at=r.effective_activity_at,
        last_message_preview=_resolve_last_message_preview(
            r.last_message_body,
            bool(r.last_message_is_deleted),
            kind=last_kind,
            notice_type=r.last_message_system_notice_type,
            actor_display_name=r.last_message_sender_display_name,
            target_display_name=r.last_message_target_display_name,
            new_group_name=r.last_message_new_group_name,
            actor_user_id=r.last_message_sender_id,
            target_user_id=r.last_message_target_user_id,
        ),
        last_message_sender_id=r.last_message_sender_id,
        last_message_sender_display_name=r.last_message_sender_display_name,
        last_message_kind=last_kind,
        unread_count=int(r.unread_count),
        first_unread_seq=r.first_unread_seq,
        last_read_seq=r.last_read_seq,
        is_hidden=bool(r.is_hidden),
        is_blocked_by_me=bool(r.is_blocked_by_me),
        last_message_is_deleted=bool(r.last_message_is_deleted),
        can_modify_messages=bool(r.can_modify_messages),
        group_description=group_description,
        active_member_count=active_member_count,
        viewer_role=viewer_role,
        membership_status=membership_status,
        partner_presence=partner_presence,
    )


def _conversation_summary_sql(
    viewer_expr: str,
    *,
    include_viewer_id: bool = False,
    cm_join_extra: str = "",
    from_conversations_first: bool = True,
    where_clause: str = "",
    order_limit_clause: str = "",
) -> str:
    viewer_col = "                cm.user_id AS viewer_id,\n" if include_viewer_id else ""
    base_from = (
        f"""FROM conversations c
            JOIN conversation_members cm
              ON cm.conversation_id = c.id
             AND cm.user_id = {viewer_expr}{cm_join_extra}"""
        if from_conversations_first
        else """FROM conversation_members cm
            JOIN conversations c ON c.id = cm.conversation_id"""
    )
    where_sql = f"\n            WHERE {where_clause}" if where_clause else ""
    order_sql = f"\n            {order_limit_clause}" if order_limit_clause else ""
    return f"""
            SELECT
{viewer_col}                c.id AS conversation_id,
                c.type AS conversation_type,
                CASE
                    WHEN c.type = 'group' AND cm.status <> 'active'
                        THEN COALESCE(cm.departed_group_name_snapshot, c.group_name)
                    ELSE c.group_name
                END AS group_name,
                CASE
                    WHEN c.type = 'group' AND cm.status = 'active'
                        THEN c.group_description
                    ELSE NULL
                END AS group_description,
                c.created_at AS created_at,
                {_LAST_MESSAGE_AT_EXPR} AS last_message_at,
                {_EFFECTIVE_ACTIVITY_AT_EXPR} AS effective_activity_at,
                cm.last_read_seq AS last_read_seq,
                cm.is_hidden AS is_hidden,
                CASE
                    WHEN c.type = 'group' AND cm.status = 'active'
                        THEN cm.role
                    ELSE NULL
                END AS viewer_role,
                CASE
                    WHEN c.type = 'group' THEN cm.status
                    ELSE NULL
                END AS membership_status,
                {_is_blocked_by_me_sql(viewer_expr)} AS is_blocked_by_me,
                {_can_modify_messages_sql(viewer_expr)} AS can_modify_messages,
                u.id AS partner_id,
                u.display_name AS partner_display_name,
                u.username AS partner_username,
                u.last_seen_at AS partner_last_seen_at,
                CASE
                    WHEN c.type = 'group' AND cm.status = 'active'
                        THEN grp_cnt.active_member_count
                    ELSE NULL
                END AS active_member_count,
                latest.body AS last_message_body,
                latest.sender_id AS last_message_sender_id,
                latest.sender_display_name AS last_message_sender_display_name,
                latest.kind AS last_message_kind,
                latest.system_notice_type AS last_message_system_notice_type,
                latest.target_display_name AS last_message_target_display_name,
                latest.system_target_user_id AS last_message_target_user_id,
                latest.system_new_group_name AS last_message_new_group_name,
                COALESCE(latest.is_deleted, FALSE) AS last_message_is_deleted,
                COALESCE(unread.unread_count, 0) AS unread_count,
                unread.first_unread_seq AS first_unread_seq
            {base_from}
            LEFT JOIN users u
              ON c.type = 'dm'
             AND u.id = CASE
                  WHEN c.dm_user_low_id = {viewer_expr} THEN c.dm_user_high_id
                  ELSE c.dm_user_low_id
              END
            LEFT JOIN LATERAL (
                SELECT COUNT(*)::bigint AS active_member_count
                FROM conversation_members cm_cnt
                WHERE c.type = 'group'
                  AND cm_cnt.conversation_id = c.id
                  AND cm_cnt.status = 'active'
            ) grp_cnt ON c.type = 'group' AND cm.status = 'active'
            LEFT JOIN LATERAL (
                SELECT
                    m.body,
                    m.sender_id,
                    sender_u.display_name AS sender_display_name,
                    m.kind,
                    m.system_notice_type,
                    m.system_target_user_id,
                    target_u.display_name AS target_display_name,
                    m.system_new_group_name,
                    (m.deleted_at IS NOT NULL) AS is_deleted
                FROM messages m
                JOIN users sender_u ON sender_u.id = m.sender_id
                LEFT JOIN users target_u ON target_u.id = m.system_target_user_id
                WHERE m.conversation_id = c.id
                  AND {_visible_message_sql(viewer_expr)}
                  AND (
                      cm.cleared_at IS NULL
                      OR (m.created_at, m.seq) > (cm.cleared_at, COALESCE(cm.cleared_before_seq, 0))
                  )
                  AND {_joined_cutoff_sql(viewer_expr)}
                ORDER BY m.created_at DESC, m.seq DESC
                LIMIT 1
            ) latest ON TRUE
            LEFT JOIN LATERAL (
                SELECT
                    COUNT(*)::bigint AS unread_count,
                    MIN(m.seq) AS first_unread_seq
                FROM messages m
                WHERE m.conversation_id = c.id
                  AND m.kind = 'user_message'
                  AND m.sender_id <> {viewer_expr}
                  AND m.seq > COALESCE(cm.last_read_seq, 0)
                  AND {_visible_message_sql(viewer_expr)}
                  AND (
                      cm.cleared_at IS NULL
                      OR (m.created_at, m.seq) > (cm.cleared_at, COALESCE(cm.cleared_before_seq, 0))
                  )
                  AND {_joined_cutoff_sql(viewer_expr)}
            ) unread ON TRUE{where_sql}{order_sql}
            """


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
        effective_limit = min(max(1, limit), MAX_VISIBLE_DMS_LIMIT)
        params: dict[str, object] = {
            "user_id": user_id,
            "fetch_limit": effective_limit + 1,
        }
        filter_clause = ""
        if sidebar_filter == "dm":
            filter_clause = "\n              AND c.type = 'dm'"
        elif sidebar_filter == "groups":
            filter_clause = "\n              AND c.type = 'group'"
        elif sidebar_filter == "unread":
            filter_clause = "\n              AND COALESCE(unread.unread_count, 0) > 0"
        cursor_clause = ""
        if cursor is not None:
            cursor_ts, cursor_id = cursor
            params["cursor_ts"] = cursor_ts
            params["cursor_id"] = cursor_id
            cursor_clause = f"""
              AND (
                  {_EFFECTIVE_ACTIVITY_AT_EXPR} < :cursor_ts
                  OR (
                      {_EFFECTIVE_ACTIVITY_AT_EXPR} = :cursor_ts
                      AND c.id > :cursor_id
                  )
              )
            """
        stmt = text(
            _conversation_summary_sql(
                ":user_id",
                where_clause=f"""cm.is_hidden = FALSE
              AND (
                  (
                      c.type = 'dm'
                      AND (
                          cm.opened_at IS NOT NULL
                          OR c.last_message_at IS NOT NULL
                          OR cm.last_isolated_message_at IS NOT NULL
                      )
                  )
                  OR (
                      c.type = 'group'
                      AND (
                          cm.status = 'active'
                          OR (cm.status IN ('left', 'removed') AND cm.sidebar_removed_at IS NULL)
                      )
                  )
              )
              {filter_clause}
              {cursor_clause}""",
                order_limit_clause=(
                    f"ORDER BY {_EFFECTIVE_ACTIVITY_AT_EXPR} DESC, c.id ASC\n"
                    "            LIMIT :fetch_limit"
                ),
            )
        )
        rows = (await self._session.execute(stmt, params)).all()
        has_more = len(rows) > effective_limit
        page_rows = rows[:effective_limit]
        items = [_row_to_conversation_summary(row) for row in page_rows]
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
            _conversation_summary_sql(
                ":user_id",
                cm_join_extra=(
                    "\n             AND (cm.status = 'active' "
                    "OR (cm.status IN ('left', 'removed') AND cm.sidebar_removed_at IS NULL))"
                ),
                where_clause="c.id = :conversation_id",
            )
        )
        row = (
            await self._session.execute(
                stmt, {"conversation_id": conversation_id, "user_id": user_id}
            )
        ).one_or_none()
        if row is None:
            return None
        return _row_to_conversation_summary(row)

    async def get_conversations_for_members(
        self,
        *,
        conversation_id: UUID,
        user_ids: list[UUID],
    ) -> dict[UUID, ConversationSummary]:
        if not user_ids:
            return {}
        stmt = text(
            _conversation_summary_sql(
                "cm.user_id",
                include_viewer_id=True,
                from_conversations_first=False,
                where_clause=(
                    "cm.conversation_id = :conversation_id\n"
                    "              AND cm.status = 'active'\n"
                    "              AND cm.user_id = ANY(:user_ids)"
                ),
            )
        )
        rows = (
            await self._session.execute(
                stmt,
                {"conversation_id": conversation_id, "user_ids": user_ids},
            )
        ).all()
        return {row.viewer_id: _row_to_conversation_summary(row) for row in rows}

    async def _load_group_visibility_intervals(
        self,
        *,
        conversation_id: UUID,
        user_ids: list[UUID],
    ) -> dict[UUID, tuple[VisibilityInterval, ...]]:
        if not user_ids:
            return {}
        iv_rows = (
            await self._session.execute(
                select(
                    GroupMembershipIntervalModel.user_id,
                    GroupMembershipIntervalModel.start_seq,
                    GroupMembershipIntervalModel.start_at,
                    GroupMembershipIntervalModel.end_seq,
                )
                .where(
                    GroupMembershipIntervalModel.conversation_id == conversation_id,
                    GroupMembershipIntervalModel.user_id.in_(user_ids),
                    GroupMembershipIntervalModel.is_discarded.is_(False),
                )
                .order_by(GroupMembershipIntervalModel.start_seq.asc())
            )
        ).all()
        grouped: dict[UUID, list[VisibilityInterval]] = {uid: [] for uid in user_ids}
        for iv_row in iv_rows:
            grouped[iv_row.user_id].append(
                VisibilityInterval(
                    start_seq=iv_row.start_seq,
                    start_at=iv_row.start_at,
                    end_seq=iv_row.end_seq,
                )
            )
        return {uid: tuple(items) for uid, items in grouped.items()}

    async def get_participant_visibilities(
        self,
        *,
        conversation_id: UUID,
        user_ids: list[UUID],
    ) -> dict[UUID, ParticipantVisibility]:
        if not user_ids:
            return {}
        stmt = (
            select(
                ConversationMemberModel.user_id,
                ConversationMemberModel.conversation_id,
                ConversationMemberModel.cleared_at,
                ConversationMemberModel.cleared_before_seq,
                ConversationMemberModel.joined_at,
                ConversationMemberModel.joined_after_seq,
                ConversationMemberModel.status,
                ConversationModel.type.label("conversation_type"),
            )
            .join(
                ConversationModel, ConversationModel.id == ConversationMemberModel.conversation_id
            )
            .where(
                ConversationMemberModel.conversation_id == conversation_id,
                ConversationMemberModel.user_id.in_(user_ids),
                (ConversationMemberModel.status == "active")
                | (
                    ConversationMemberModel.status.in_(("left", "removed"))
                    & ConversationMemberModel.sidebar_removed_at.is_(None)
                ),
            )
        )
        rows = (await self._session.execute(stmt)).all()
        if not rows:
            return {}
        is_group = rows[0].conversation_type == "group"
        intervals_by_user = (
            await self._load_group_visibility_intervals(
                conversation_id=conversation_id,
                user_ids=[row.user_id for row in rows],
            )
            if is_group
            else {}
        )
        return {
            row.user_id: ParticipantVisibility(
                conversation_id=row.conversation_id,
                cleared_at=row.cleared_at,
                cleared_before_seq=row.cleared_before_seq,
                joined_at=row.joined_at,
                joined_after_seq=row.joined_after_seq,
                is_read_only=row.status != "active",
                visibility_intervals=intervals_by_user.get(row.user_id) if is_group else None,
            )
            for row in rows
        }

    async def get_participant_visibility(
        self,
        *,
        conversation_id: UUID,
        user_id: UUID,
    ) -> ParticipantVisibility | None:
        result = await self.get_participant_visibilities(
            conversation_id=conversation_id,
            user_ids=[user_id],
        )
        return result.get(user_id)

    async def is_member(self, *, conversation_id: UUID, user_id: UUID) -> bool:
        stmt = select(ConversationMemberModel.conversation_id).where(
            ConversationMemberModel.conversation_id == conversation_id,
            ConversationMemberModel.user_id == user_id,
            ConversationMemberModel.status == "active",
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
            f"""
            SELECT
                cm.user_id AS viewer_id,
                c.id AS conversation_id,
                c.type AS conversation_type,
                c.group_name AS group_name,
                c.group_description AS group_description,
                c.created_at AS created_at,
                {_LAST_MESSAGE_AT_EXPR} AS last_message_at,
                cm.last_read_seq AS last_read_seq,
                cm.is_hidden AS is_hidden,
                cm.role AS viewer_role,
                CASE WHEN c.type = 'group' THEN cm.status ELSE NULL END AS membership_status,
                {_is_blocked_by_me_sql("cm.user_id")} AS is_blocked_by_me,
                {_can_modify_messages_sql("cm.user_id")} AS can_modify_messages,
                u.id AS partner_id,
                u.display_name AS partner_display_name,
                u.username AS partner_username,
                u.last_seen_at AS partner_last_seen_at,
                grp_cnt.active_member_count AS active_member_count,
                sender_u.display_name AS last_message_sender_display_name,
                COALESCE(unread.unread_count, 0) AS unread_count,
                unread.first_unread_seq AS first_unread_seq
            FROM conversation_members cm
            JOIN conversations c ON c.id = cm.conversation_id
            JOIN users sender_u ON sender_u.id = :latest_sender_id
            LEFT JOIN users u
              ON c.type = 'dm'
             AND u.id = CASE
                WHEN c.dm_user_low_id = cm.user_id THEN c.dm_user_high_id
                ELSE c.dm_user_low_id
            END
            LEFT JOIN LATERAL (
                SELECT COUNT(*)::bigint AS active_member_count
                FROM conversation_members cm_cnt
                WHERE c.type = 'group'
                  AND cm_cnt.conversation_id = c.id
                  AND cm_cnt.status = 'active'
            ) grp_cnt ON c.type = 'group'
            LEFT JOIN LATERAL (
                SELECT
                    COUNT(*)::bigint AS unread_count,
                    MIN(m.seq) AS first_unread_seq
                FROM messages m
                WHERE m.conversation_id = c.id
                  AND m.kind = 'user_message'
                  AND m.sender_id <> cm.user_id
                  AND m.seq > COALESCE(cm.last_read_seq, 0)
                  AND {_visible_message_sql("cm.user_id")}
                  AND (
                      cm.cleared_at IS NULL
                      OR (m.created_at, m.seq) > (cm.cleared_at, COALESCE(cm.cleared_before_seq, 0))
                  )
                  AND {_joined_cutoff_sql("cm.user_id")}
            ) unread ON TRUE
            WHERE cm.conversation_id = :conversation_id
              AND cm.status = 'active'
            """
        )
        rows = (
            await self._session.execute(
                stmt,
                {
                    "conversation_id": conversation_id,
                    "latest_sender_id": latest_message_sender_id,
                },
            )
        ).all()
        results: list[tuple[UUID, ConversationSummary]] = []
        for row in rows:
            effective_activity_at = (
                row.last_message_at
                if row.last_message_at is not None
                else latest_message_created_at
            )
            is_dm = row.conversation_type == "dm"
            partner = (
                DirectoryUserEntry(
                    id=row.partner_id,
                    display_name=row.partner_display_name,
                    username=row.partner_username,
                )
                if is_dm
                else None
            )
            title = row.partner_display_name if is_dm else (row.group_name or "Group")
            summary = ConversationSummary(
                id=row.conversation_id,
                type="dm" if is_dm else "group",
                title=title,
                partner=partner,
                created_at=row.created_at,
                last_message_at=row.last_message_at,
                effective_activity_at=effective_activity_at,
                last_message_preview=preview,
                last_message_sender_id=latest_message_sender_id,
                last_message_sender_display_name=row.last_message_sender_display_name,
                last_message_kind="user_message",
                unread_count=int(row.unread_count),
                first_unread_seq=row.first_unread_seq,
                last_read_seq=row.last_read_seq,
                is_hidden=bool(row.is_hidden),
                is_blocked_by_me=bool(row.is_blocked_by_me),
                last_message_is_deleted=False,
                can_modify_messages=bool(row.can_modify_messages),
                group_description=None if is_dm else row.group_description,
                active_member_count=(
                    None
                    if is_dm
                    else (
                        int(row.active_member_count) if row.active_member_count is not None else 0
                    )
                ),
                viewer_role=None if is_dm else row.viewer_role,
                membership_status=None if is_dm else row.membership_status,
                partner_presence=(
                    PartnerPresence(
                        is_online=False,
                        last_seen_at=row.partner_last_seen_at,
                    )
                    if is_dm and bool(row.can_modify_messages)
                    else None
                ),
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
                ConversationMemberModel.joined_at,
                ConversationMemberModel.joined_after_seq,
                ConversationModel.type.label("conversation_type"),
            )
            .join(
                ConversationModel, ConversationModel.id == ConversationMemberModel.conversation_id
            )
            .where(
                ConversationMemberModel.conversation_id == conversation_id,
                ConversationMemberModel.user_id == user_id,
                (ConversationMemberModel.status == "active")
                | (
                    ConversationMemberModel.status.in_(("left", "removed"))
                    & ConversationMemberModel.sidebar_removed_at.is_(None)
                ),
            )
            .with_for_update(of=ConversationMemberModel)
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
        joined_at: datetime = member_row.joined_at
        joined_after_seq: int | None = member_row.joined_after_seq
        is_group: bool = member_row.conversation_type == "group"

        interval_clause = (
            """EXISTS (
                  SELECT 1
                  FROM group_membership_intervals gmi
                  WHERE gmi.conversation_id = m.conversation_id
                    AND gmi.user_id = :user_id
                    AND gmi.is_discarded = FALSE
                    AND m.seq > gmi.start_seq
                    AND m.created_at >= gmi.start_at
                    AND (gmi.end_seq IS NULL OR m.seq <= gmi.end_seq)
              )"""
            if is_group
            else """(
                  CAST(:joined_after_seq AS BIGINT) IS NULL
                  OR (m.seq > CAST(:joined_after_seq AS BIGINT) AND m.created_at >= :joined_at)
              )"""
        )

        max_seq_stmt = text(
            f"""
            SELECT COALESCE(MAX(m.seq), 0) AS max_seq
            FROM messages m
            WHERE m.conversation_id = :conversation_id
              AND (m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :user_id)
              AND (
                  CAST(:cleared_at AS TIMESTAMPTZ) IS NULL
                  OR (m.created_at, m.seq) > (CAST(:cleared_at AS TIMESTAMPTZ), :cleared_before_seq)
              )
              AND {interval_clause}
            """
        )
        max_seq = int(
            (
                await self._session.execute(
                    max_seq_stmt,
                    {
                        "conversation_id": conversation_id,
                        "user_id": user_id,
                        "cleared_at": cleared_at,
                        "cleared_before_seq": cleared_before_seq,
                        "joined_after_seq": joined_after_seq,
                        "joined_at": joined_at,
                    },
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
                                THEN :now_utc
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
            f"""
            SELECT
                COUNT(*)::bigint AS unread_count,
                MIN(m.seq) AS first_unread_seq
            FROM messages m
            WHERE m.conversation_id = :conversation_id
              AND m.kind = 'user_message'
              AND m.sender_id <> :user_id
              AND m.seq > :cursor_seq
              AND (m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :user_id)
              AND (
                  CAST(:cleared_at AS TIMESTAMPTZ) IS NULL
                  OR (m.created_at, m.seq) > (CAST(:cleared_at AS TIMESTAMPTZ), :cleared_before_seq)
              )
              AND {interval_clause}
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
                    "joined_after_seq": joined_after_seq,
                    "joined_at": joined_at,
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
        conv_stmt = select(ConversationModel.id).where(
            ConversationModel.id == conversation_id,
            ConversationModel.type == "dm",
        )
        if (await self._session.execute(conv_stmt)).scalar_one_or_none() is None:
            return None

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
            conv_match_clause = (
                "(c.type = 'dm' AND u.username_normalized LIKE :like_pattern ESCAPE '\\')"
            )
        else:
            match_clause = (
                "(u.username_normalized LIKE :like_pattern ESCAPE '\\' "
                "OR lower(u.display_name) LIKE :like_pattern ESCAPE '\\')"
            )
            conv_match_clause = (
                "((c.type = 'dm' AND ("
                "u.username_normalized LIKE :like_pattern ESCAPE '\\' "
                "OR lower(u.display_name) LIKE :like_pattern ESCAPE '\\')) "
                "OR (c.type = 'group' AND lower("
                "CASE WHEN cm.status = 'active' THEN c.group_name "
                "ELSE COALESCE(cm.departed_group_name_snapshot, c.group_name) END"
                ") LIKE :like_pattern ESCAPE '\\'))"
            )

        conv_stmt = text(
            _conversation_summary_sql(
                ":user_id",
                where_clause=f"""cm.is_hidden = FALSE
              AND (
                  (
                      c.type = 'dm'
                      AND (
                          cm.opened_at IS NOT NULL
                          OR c.last_message_at IS NOT NULL
                          OR cm.last_isolated_message_at IS NOT NULL
                      )
                  )
                  OR (
                      c.type = 'group'
                      AND (
                          cm.status = 'active'
                          OR (cm.status IN ('left', 'removed') AND cm.sidebar_removed_at IS NULL)
                      )
                  )
              )
              AND {conv_match_clause}""",
                order_limit_clause=(
                    f"ORDER BY {_EFFECTIVE_ACTIVITY_AT_EXPR} DESC, c.id ASC\n"
                    "            LIMIT :limit"
                ),
            )
        )
        conv_rows = (await self._session.execute(conv_stmt, params)).all()
        conversations = [_row_to_conversation_summary(row) for row in conv_rows]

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

    async def get_group_members_sorted(
        self,
        *,
        conversation_id: UUID,
    ) -> list[GroupMemberEntry]:
        stmt = text(
            """
            SELECT
                cm.user_id AS id,
                u.display_name AS display_name,
                u.username AS username,
                cm.role AS role,
                cm.joined_at AS joined_at
            FROM conversation_members cm
            JOIN users u ON u.id = cm.user_id
            WHERE cm.conversation_id = :conversation_id
              AND cm.status = 'active'
            ORDER BY
                CASE WHEN cm.role = 'admin' THEN 0 ELSE 1 END ASC,
                lower(u.display_name) ASC,
                u.username_normalized ASC,
                u.id ASC
            """
        )
        rows = (await self._session.execute(stmt, {"conversation_id": conversation_id})).all()
        return [
            GroupMemberEntry(
                id=row.id,
                display_name=row.display_name,
                username=row.username,
                role=row.role,
                joined_at=row.joined_at,
            )
            for row in rows
        ]

    async def get_group_detail(
        self,
        *,
        conversation_id: UUID,
        user_id: UUID,
    ) -> GroupDetail | None:
        conv_stmt = text(
            """
            SELECT
                c.id AS id,
                c.group_name AS group_name,
                c.group_description AS group_description,
                c.created_at AS created_at,
                cm.role AS viewer_role
            FROM conversations c
            JOIN conversation_members cm
              ON cm.conversation_id = c.id
             AND cm.user_id = :user_id
             AND cm.status = 'active'
            WHERE c.id = :conversation_id
              AND c.type = 'group'
            """
        )
        row = (
            await self._session.execute(
                conv_stmt,
                {"conversation_id": conversation_id, "user_id": user_id},
            )
        ).one_or_none()
        if row is None or row.group_name is None:
            return None

        members = await self.get_group_members_sorted(conversation_id=conversation_id)
        return GroupDetail(
            id=row.id,
            name=row.group_name,
            description=row.group_description,
            created_at=row.created_at,
            active_member_count=len(members),
            max_members=GROUP_MAX_MEMBERS,
            viewer_role=row.viewer_role,
            members=members,
        )

    async def create_group(
        self,
        *,
        creator_id: UUID,
        creator_display_name: str,
        target_member_ids: list[UUID],
        group_name: str,
        group_description: str | None,
        now_utc: datetime,
    ) -> tuple[UUID, UUID, int, str]:
        insert_conv_stmt = (
            pg_insert(ConversationModel)
            .values(
                type="group",
                dm_user_low_id=None,
                dm_user_high_id=None,
                group_name=group_name,
                group_description=group_description,
                created_by_user_id=creator_id,
                created_at=now_utc,
                last_message_at=now_utc,
            )
            .returning(ConversationModel.id)
        )
        conversation_id: UUID = (await self._session.execute(insert_conv_stmt)).scalar_one()

        all_member_ids = sorted([creator_id, *target_member_ids])
        member_rows = [
            {
                "conversation_id": conversation_id,
                "user_id": member_id,
                "role": "admin" if member_id == creator_id else "member",
                "status": "active",
                "joined_at": now_utc,
                "opened_at": now_utc if member_id == creator_id else None,
                "joined_after_seq": None,
            }
            for member_id in all_member_ids
        ]
        await self._session.execute(pg_insert(ConversationMemberModel), member_rows)

        interval_rows = [
            {
                "conversation_id": conversation_id,
                "user_id": member_id,
                "start_seq": 0,
                "start_at": now_utc,
                "end_seq": None,
                "end_at": None,
                "is_discarded": False,
            }
            for member_id in all_member_ids
        ]
        await self._session.execute(pg_insert(GroupMembershipIntervalModel), interval_rows)

        notice_body = format_system_notice_text(
            notice_type="group_created",
            actor_display_name=creator_display_name,
        )
        notice_row = (
            await self._session.execute(
                text(
                    """
                    INSERT INTO messages (
                        conversation_id,
                        sender_id,
                        body,
                        kind,
                        system_notice_type,
                        created_at
                    )
                    VALUES (
                        :conversation_id,
                        :sender_id,
                        :body,
                        'system_notice',
                        'group_created',
                        :created_at
                    )
                    RETURNING id, seq
                    """
                ),
                {
                    "conversation_id": conversation_id,
                    "sender_id": creator_id,
                    "body": notice_body,
                    "created_at": now_utc,
                },
            )
        ).one()

        return conversation_id, notice_row.id, int(notice_row.seq), notice_body

    async def lock_group_and_get_active_members(
        self,
        *,
        conversation_id: UUID,
    ) -> tuple[str, str | None, datetime, datetime | None, dict[UUID, GroupRole]] | None:
        conv_stmt = (
            select(
                ConversationModel.group_name,
                ConversationModel.group_description,
                ConversationModel.created_at,
                ConversationModel.last_message_at,
            )
            .where(
                ConversationModel.id == conversation_id,
                ConversationModel.type == "group",
            )
            .with_for_update()
        )
        conv_row = (await self._session.execute(conv_stmt)).one_or_none()
        if conv_row is None or conv_row.group_name is None:
            return None

        members_stmt = select(
            ConversationMemberModel.user_id,
            ConversationMemberModel.role,
        ).where(
            ConversationMemberModel.conversation_id == conversation_id,
            ConversationMemberModel.status == "active",
        )
        member_rows = (await self._session.execute(members_stmt)).all()
        active_roles: dict[UUID, GroupRole] = {row.user_id: row.role for row in member_rows}
        return (
            conv_row.group_name,
            conv_row.group_description,
            conv_row.created_at,
            conv_row.last_message_at,
            active_roles,
        )

    async def add_group_members(
        self,
        *,
        conversation_id: UUID,
        actor_id: UUID,
        actor_display_name: str,
        targets: list[DirectoryUserEntry],
        created_at: datetime,
        current_last_message_at: datetime | None,
        now_utc: datetime,
    ) -> tuple[
        datetime,
        list[GroupMemberEntry],
        list[tuple[UUID, int, str, datetime, UUID]],
    ]:
        baseline_ts = current_last_message_at if current_last_message_at is not None else created_at
        effective_now = max(now_utc, baseline_ts)

        max_seq_stmt = text(
            "SELECT COALESCE(MAX(seq), 0)::bigint AS max_seq "
            "FROM messages WHERE conversation_id = :conversation_id"
        )
        current_max_seq = int(
            (
                await self._session.execute(max_seq_stmt, {"conversation_id": conversation_id})
            ).scalar_one()
        )

        sorted_targets = sorted(
            targets,
            key=lambda u: (u.display_name.lower(), u.username.lower(), str(u.id)),
        )

        added_entries: list[GroupMemberEntry] = [
            GroupMemberEntry(
                id=target.id,
                display_name=target.display_name,
                username=target.username,
                role="member",
                joined_at=effective_now,
            )
            for target in sorted_targets
        ]
        member_rows = [
            {
                "conversation_id": conversation_id,
                "user_id": target.id,
                "role": "member",
                "status": "active",
                "left_at": None,
                "joined_at": effective_now,
                "opened_at": None,
                "joined_after_seq": current_max_seq,
                "cleared_at": None,
                "cleared_before_seq": None,
                "last_read_seq": None,
                "last_read_at": None,
                "last_isolated_message_at": None,
                "is_hidden": False,
            }
            for target in sorted_targets
        ]
        if member_rows:
            member_insert = pg_insert(ConversationMemberModel).values(member_rows)
            await self._session.execute(
                member_insert.on_conflict_do_update(
                    index_elements=["conversation_id", "user_id"],
                    set_={
                        "role": "member",
                        "status": "active",
                        "left_at": None,
                        "joined_at": effective_now,
                        "opened_at": None,
                        "joined_after_seq": current_max_seq,
                        "cleared_at": None,
                        "cleared_before_seq": None,
                        "last_read_seq": case(
                            (ConversationMemberModel.sidebar_removed_at.is_not(None), None),
                            else_=ConversationMemberModel.last_read_seq,
                        ),
                        "last_read_at": case(
                            (ConversationMemberModel.sidebar_removed_at.is_not(None), None),
                            else_=ConversationMemberModel.last_read_at,
                        ),
                        "last_isolated_message_at": None,
                        "is_hidden": False,
                        "joined_order_seq": text(
                            "nextval('conversation_members_joined_order_seq')"
                        ),
                        "departed_group_name_snapshot": None,
                        "departed_last_activity_at": None,
                        "sidebar_removed_at": None,
                    },
                    where=(ConversationMemberModel.status != "active"),
                )
            )
            interval_rows = [
                {
                    "conversation_id": conversation_id,
                    "user_id": target.id,
                    "start_seq": current_max_seq,
                    "start_at": effective_now,
                    "end_seq": None,
                    "end_at": None,
                    "is_discarded": False,
                }
                for target in sorted_targets
            ]
            await self._session.execute(pg_insert(GroupMembershipIntervalModel), interval_rows)

        notice_payloads: list[dict[str, object]] = []
        notice_body_by_target: dict[UUID, str] = {}
        for target in sorted_targets:
            notice_body = format_system_notice_text(
                notice_type="member_added",
                actor_display_name=actor_display_name,
                target_display_name=target.display_name,
            )
            notice_body_by_target[target.id] = notice_body
            notice_payloads.append(
                {
                    "conversation_id": conversation_id,
                    "sender_id": actor_id,
                    "body": notice_body,
                    "kind": "system_notice",
                    "system_notice_type": "member_added",
                    "system_target_user_id": target.id,
                    "created_at": effective_now,
                }
            )

        system_notices: list[tuple[UUID, int, str, datetime, UUID]] = []
        if notice_payloads:
            notice_rows = (
                await self._session.execute(
                    text(
                        """
                        INSERT INTO messages (
                            conversation_id,
                            sender_id,
                            body,
                            kind,
                            system_notice_type,
                            system_target_user_id,
                            created_at
                        )
                        SELECT
                            t.conversation_id,
                            t.sender_id,
                            t.body,
                            t.kind,
                            t.system_notice_type,
                            t.system_target_user_id,
                            t.created_at
                        FROM UNNEST(
                            CAST(:conversation_ids AS UUID[]),
                            CAST(:sender_ids AS UUID[]),
                            CAST(:bodies AS TEXT[]),
                            CAST(:kinds AS VARCHAR[]),
                            CAST(:notice_types AS VARCHAR[]),
                            CAST(:target_user_ids AS UUID[]),
                            CAST(:created_ats AS TIMESTAMPTZ[])
                        ) AS t(
                            conversation_id,
                            sender_id,
                            body,
                            kind,
                            system_notice_type,
                            system_target_user_id,
                            created_at
                        )
                        RETURNING id, seq, system_target_user_id
                        """
                    ),
                    {
                        "conversation_ids": [p["conversation_id"] for p in notice_payloads],
                        "sender_ids": [p["sender_id"] for p in notice_payloads],
                        "bodies": [p["body"] for p in notice_payloads],
                        "kinds": [p["kind"] for p in notice_payloads],
                        "notice_types": [p["system_notice_type"] for p in notice_payloads],
                        "target_user_ids": [p["system_target_user_id"] for p in notice_payloads],
                        "created_ats": [p["created_at"] for p in notice_payloads],
                    },
                )
            ).all()
            row_by_target = {r.system_target_user_id: r for r in notice_rows}
            for target in sorted_targets:
                nr = row_by_target[target.id]
                system_notices.append(
                    (
                        nr.id,
                        int(nr.seq),
                        notice_body_by_target[target.id],
                        effective_now,
                        target.id,
                    )
                )

        await self._session.execute(
            text(
                "UPDATE conversations SET last_message_at = :effective_now "
                "WHERE id = :conversation_id"
            ),
            {"effective_now": effective_now, "conversation_id": conversation_id},
        )
        return effective_now, added_entries, system_notices

    async def update_group(
        self,
        *,
        conversation_id: UUID,
        actor_id: UUID,
        actor_display_name: str,
        new_name: str,
        new_description: str | None,
        renamed: bool,
        description_changed: bool,
        created_at: datetime,
        current_last_message_at: datetime | None,
        now_utc: datetime,
    ) -> tuple[datetime, tuple[UUID, int, str, datetime] | None]:
        baseline_ts = current_last_message_at if current_last_message_at is not None else created_at
        if not renamed and not description_changed:
            return baseline_ts, None

        if not renamed:
            await self._session.execute(
                text(
                    "UPDATE conversations SET group_description = :group_description "
                    "WHERE id = :conversation_id"
                ),
                {
                    "group_description": new_description,
                    "conversation_id": conversation_id,
                },
            )
            return baseline_ts, None

        effective_now = max(now_utc, baseline_ts)
        await self._session.execute(
            text(
                """
                UPDATE conversations
                SET group_name = :group_name,
                    group_description = :group_description,
                    last_message_at = :effective_now
                WHERE id = :conversation_id
                """
            ),
            {
                "group_name": new_name,
                "group_description": new_description,
                "effective_now": effective_now,
                "conversation_id": conversation_id,
            },
        )
        notice_body = format_system_notice_text(
            notice_type="group_renamed",
            actor_display_name=actor_display_name,
            new_group_name=new_name,
        )
        notice_row = (
            await self._session.execute(
                text(
                    """
                    INSERT INTO messages (
                        conversation_id,
                        sender_id,
                        body,
                        kind,
                        system_notice_type,
                        system_new_group_name,
                        created_at
                    )
                    VALUES (
                        :conversation_id,
                        :sender_id,
                        :body,
                        'system_notice',
                        'group_renamed',
                        :new_group_name,
                        :created_at
                    )
                    RETURNING id, seq
                    """
                ),
                {
                    "conversation_id": conversation_id,
                    "sender_id": actor_id,
                    "body": notice_body,
                    "new_group_name": new_name,
                    "created_at": effective_now,
                },
            )
        ).one()
        return effective_now, (notice_row.id, int(notice_row.seq), notice_body, effective_now)

    async def remove_group_member(
        self,
        *,
        conversation_id: UUID,
        actor_id: UUID,
        actor_display_name: str,
        target_id: UUID,
        target_display_name: str,
        group_name: str,
        created_at: datetime,
        current_last_message_at: datetime | None,
        now_utc: datetime,
    ) -> tuple[datetime, UUID, int, str]:
        baseline_ts = current_last_message_at if current_last_message_at is not None else created_at
        effective_now = max(now_utc, baseline_ts)

        notice_body = format_system_notice_text(
            notice_type="member_removed",
            actor_display_name=actor_display_name,
            target_display_name=target_display_name,
        )
        notice_row = (
            await self._session.execute(
                text(
                    """
                    INSERT INTO messages (
                        conversation_id,
                        sender_id,
                        body,
                        kind,
                        system_notice_type,
                        system_target_user_id,
                        created_at
                    )
                    VALUES (
                        :conversation_id,
                        :sender_id,
                        :body,
                        'system_notice',
                        'member_removed',
                        :target_user_id,
                        :created_at
                    )
                    RETURNING id, seq
                    """
                ),
                {
                    "conversation_id": conversation_id,
                    "sender_id": actor_id,
                    "body": notice_body,
                    "target_user_id": target_id,
                    "created_at": effective_now,
                },
            )
        ).one()
        notice_id: UUID = notice_row.id
        notice_seq = int(notice_row.seq)

        await self._session.execute(
            text(
                """
                UPDATE group_membership_intervals
                SET end_seq = :end_seq,
                    end_at = :end_at
                WHERE conversation_id = :conversation_id
                  AND user_id = :target_id
                  AND end_seq IS NULL
                  AND is_discarded = FALSE
                """
            ),
            {
                "end_seq": notice_seq,
                "end_at": effective_now,
                "conversation_id": conversation_id,
                "target_id": target_id,
            },
        )

        await self._session.execute(
            text(
                """
                UPDATE conversation_members
                SET status = 'removed',
                    role = 'member',
                    left_at = :effective_now,
                    departed_group_name_snapshot = :group_name,
                    departed_last_activity_at = :effective_now
                WHERE conversation_id = :conversation_id
                  AND user_id = :target_id
                """
            ),
            {
                "effective_now": effective_now,
                "group_name": group_name,
                "conversation_id": conversation_id,
                "target_id": target_id,
            },
        )

        await self._session.execute(
            text(
                "UPDATE conversations SET last_message_at = :effective_now "
                "WHERE id = :conversation_id"
            ),
            {"effective_now": effective_now, "conversation_id": conversation_id},
        )
        return effective_now, notice_id, notice_seq, notice_body

    async def get_group_member_leave_state(
        self,
        *,
        conversation_id: UUID,
        user_id: UUID,
    ) -> tuple[str, datetime | None] | None:
        stmt = select(
            ConversationMemberModel.status,
            ConversationMemberModel.sidebar_removed_at,
        ).where(
            ConversationMemberModel.conversation_id == conversation_id,
            ConversationMemberModel.user_id == user_id,
        )
        row = (await self._session.execute(stmt)).one_or_none()
        if row is None:
            return None
        return row.status, row.sidebar_removed_at

    async def leave_group(
        self,
        *,
        conversation_id: UUID,
        caller_id: UUID,
        caller_display_name: str,
        caller_was_admin: bool,
        group_name: str,
        created_at: datetime,
        current_last_message_at: datetime | None,
        now_utc: datetime,
    ) -> tuple[
        datetime,
        UUID,
        int,
        str,
        UUID | None,
        str | None,
        UUID | None,
        int | None,
        str | None,
    ]:
        baseline_ts = current_last_message_at if current_last_message_at is not None else created_at
        effective_now = max(now_utc, baseline_ts)

        left_notice_body = format_system_notice_text(
            notice_type="member_left",
            actor_display_name=caller_display_name,
        )
        left_notice_row = (
            await self._session.execute(
                text(
                    """
                    INSERT INTO messages (
                        conversation_id,
                        sender_id,
                        body,
                        kind,
                        system_notice_type,
                        system_target_user_id,
                        created_at
                    )
                    VALUES (
                        :conversation_id,
                        :sender_id,
                        :body,
                        'system_notice',
                        'member_left',
                        NULL,
                        :created_at
                    )
                    RETURNING id, seq
                    """
                ),
                {
                    "conversation_id": conversation_id,
                    "sender_id": caller_id,
                    "body": left_notice_body,
                    "created_at": effective_now,
                },
            )
        ).one()
        left_notice_id: UUID = left_notice_row.id
        left_notice_seq = int(left_notice_row.seq)

        await self._session.execute(
            text(
                """
                UPDATE group_membership_intervals
                SET end_seq = :end_seq,
                    end_at = :end_at
                WHERE conversation_id = :conversation_id
                  AND user_id = :caller_id
                  AND end_seq IS NULL
                  AND is_discarded = FALSE
                """
            ),
            {
                "end_seq": left_notice_seq,
                "end_at": effective_now,
                "conversation_id": conversation_id,
                "caller_id": caller_id,
            },
        )

        await self._session.execute(
            text(
                """
                UPDATE conversation_members
                SET status = 'left',
                    role = 'member',
                    left_at = :effective_now,
                    departed_group_name_snapshot = :group_name,
                    departed_last_activity_at = :effective_now
                WHERE conversation_id = :conversation_id
                  AND user_id = :caller_id
                """
            ),
            {
                "effective_now": effective_now,
                "group_name": group_name,
                "conversation_id": conversation_id,
                "caller_id": caller_id,
            },
        )

        promoted_user_id: UUID | None = None
        promoted_display_name: str | None = None
        promoted_notice_id: UUID | None = None
        promoted_notice_seq: int | None = None
        promoted_notice_body: str | None = None

        if caller_was_admin:
            remaining_admin_count = int(
                (
                    await self._session.execute(
                        text(
                            """
                            SELECT COUNT(*)::int
                            FROM conversation_members
                            WHERE conversation_id = :conversation_id
                              AND status = 'active'
                              AND role = 'admin'
                            """
                        ),
                        {"conversation_id": conversation_id},
                    )
                ).scalar_one()
            )
            if remaining_admin_count == 0:
                successor = (
                    await self._session.execute(
                        text(
                            """
                            SELECT cm.user_id, u.display_name
                            FROM conversation_members cm
                            JOIN users u ON u.id = cm.user_id
                            WHERE cm.conversation_id = :conversation_id
                              AND cm.status = 'active'
                            ORDER BY cm.joined_at ASC, cm.joined_order_seq ASC, cm.user_id ASC
                            LIMIT 1
                            """
                        ),
                        {"conversation_id": conversation_id},
                    )
                ).one_or_none()
                if successor is not None:
                    promoted_user_id = successor.user_id
                    promoted_display_name = successor.display_name
                    await self._session.execute(
                        text(
                            """
                            UPDATE conversation_members
                            SET role = 'admin'
                            WHERE conversation_id = :conversation_id
                              AND user_id = :successor_id
                            """
                        ),
                        {
                            "conversation_id": conversation_id,
                            "successor_id": promoted_user_id,
                        },
                    )
                    promoted_notice_body = format_system_notice_text(
                        notice_type="member_promoted",
                        actor_display_name=promoted_display_name,
                        target_display_name=None,
                    )
                    promo_row = (
                        await self._session.execute(
                            text(
                                """
                                INSERT INTO messages (
                                    conversation_id,
                                    sender_id,
                                    body,
                                    kind,
                                    system_notice_type,
                                    system_target_user_id,
                                    created_at
                                )
                                VALUES (
                                    :conversation_id,
                                    :sender_id,
                                    :body,
                                    'system_notice',
                                    'member_promoted',
                                    NULL,
                                    :created_at
                                )
                                RETURNING id, seq
                                """
                            ),
                            {
                                "conversation_id": conversation_id,
                                "sender_id": promoted_user_id,
                                "body": promoted_notice_body,
                                "created_at": effective_now,
                            },
                        )
                    ).one()
                    promoted_notice_id = promo_row.id
                    promoted_notice_seq = int(promo_row.seq)

        await self._session.execute(
            text(
                "UPDATE conversations SET last_message_at = :effective_now "
                "WHERE id = :conversation_id"
            ),
            {"effective_now": effective_now, "conversation_id": conversation_id},
        )
        return (
            effective_now,
            left_notice_id,
            left_notice_seq,
            left_notice_body,
            promoted_user_id,
            promoted_display_name,
            promoted_notice_id,
            promoted_notice_seq,
            promoted_notice_body,
        )

    async def update_group_member_role(
        self,
        *,
        conversation_id: UUID,
        actor_id: UUID,
        actor_display_name: str,
        target_id: UUID,
        target_display_name: str,
        new_role: GroupRole,
        created_at: datetime,
        current_last_message_at: datetime | None,
        now_utc: datetime,
    ) -> tuple[datetime, UUID, int, Literal["member_promoted", "member_demoted"], str]:
        baseline_ts = current_last_message_at if current_last_message_at is not None else created_at
        effective_now = max(now_utc, baseline_ts)

        notice_type: Literal["member_promoted", "member_demoted"] = (
            "member_promoted" if new_role == "admin" else "member_demoted"
        )
        notice_body = format_system_notice_text(
            notice_type=notice_type,
            actor_display_name=actor_display_name,
            target_display_name=target_display_name,
            actor_user_id=actor_id,
            target_user_id=target_id,
        )

        await self._session.execute(
            text(
                """
                UPDATE conversation_members
                SET role = :new_role
                WHERE conversation_id = :conversation_id
                  AND user_id = :target_id
                  AND status = 'active'
                """
            ),
            {
                "new_role": new_role,
                "conversation_id": conversation_id,
                "target_id": target_id,
            },
        )

        notice_row = (
            await self._session.execute(
                text(
                    """
                    INSERT INTO messages (
                        conversation_id,
                        sender_id,
                        body,
                        kind,
                        system_notice_type,
                        system_target_user_id,
                        created_at
                    )
                    VALUES (
                        :conversation_id,
                        :sender_id,
                        :body,
                        'system_notice',
                        :notice_type,
                        :target_user_id,
                        :created_at
                    )
                    RETURNING id, seq
                    """
                ),
                {
                    "conversation_id": conversation_id,
                    "sender_id": actor_id,
                    "body": notice_body,
                    "notice_type": notice_type,
                    "target_user_id": target_id,
                    "created_at": effective_now,
                },
            )
        ).one()

        await self._session.execute(
            text(
                "UPDATE conversations SET last_message_at = :effective_now "
                "WHERE id = :conversation_id"
            ),
            {"effective_now": effective_now, "conversation_id": conversation_id},
        )
        return effective_now, notice_row.id, int(notice_row.seq), notice_type, notice_body

    async def remove_departed_group_from_sidebar(
        self,
        *,
        conversation_id: UUID,
        caller_id: UUID,
        now_utc: datetime,
    ) -> None:
        await self._session.execute(
            text(
                """
                UPDATE conversation_members
                SET sidebar_removed_at = GREATEST(:now_utc, left_at),
                    is_hidden = TRUE
                WHERE conversation_id = :conversation_id
                  AND user_id = :caller_id
                """
            ),
            {
                "now_utc": now_utc,
                "conversation_id": conversation_id,
                "caller_id": caller_id,
            },
        )
        await self._session.execute(
            text(
                """
                UPDATE group_membership_intervals
                SET is_discarded = TRUE
                WHERE conversation_id = :conversation_id
                  AND user_id = :caller_id
                  AND is_discarded = FALSE
                """
            ),
            {
                "conversation_id": conversation_id,
                "caller_id": caller_id,
            },
        )

    async def list_unblocked_dm_partner_ids(self, *, user_id: UUID) -> list[UUID]:
        stmt = text(
            """
            SELECT CASE
                WHEN c.dm_user_low_id = :user_id THEN c.dm_user_high_id
                ELSE c.dm_user_low_id
            END AS partner_id
            FROM conversations c
            WHERE c.type = 'dm'
              AND (c.dm_user_low_id = :user_id OR c.dm_user_high_id = :user_id)
              AND NOT EXISTS (
                  SELECT 1
                  FROM user_blocks ub
                  WHERE (
                      ub.blocker_user_id = c.dm_user_low_id
                      AND ub.blocked_user_id = c.dm_user_high_id
                  ) OR (
                      ub.blocker_user_id = c.dm_user_high_id
                      AND ub.blocked_user_id = c.dm_user_low_id
                  )
              )
            """
        )
        rows = (await self._session.execute(stmt, {"user_id": user_id})).scalars().all()
        return list(rows)

    async def get_dm_conversation_id_between(
        self,
        *,
        user_a_id: UUID,
        user_b_id: UUID,
    ) -> UUID | None:
        low_id, high_id = (
            (user_a_id, user_b_id) if user_a_id < user_b_id else (user_b_id, user_a_id)
        )
        stmt = text(
            """
            SELECT id
            FROM conversations
            WHERE type = 'dm'
              AND dm_user_low_id = :low_id
              AND dm_user_high_id = :high_id
            LIMIT 1
            """
        )
        return (
            await self._session.execute(stmt, {"low_id": low_id, "high_id": high_id})
        ).scalar_one_or_none()

    async def get_active_member_ids_for_conversation(
        self,
        *,
        conversation_id: UUID,
    ) -> list[UUID]:
        stmt = text(
            """
            SELECT cm.user_id
            FROM conversation_members cm
            WHERE cm.conversation_id = :conversation_id
              AND cm.status = 'active'
            """
        )
        rows = (
            (await self._session.execute(stmt, {"conversation_id": conversation_id}))
            .scalars()
            .all()
        )
        return list(rows)

    async def get_typing_dispatch_context(
        self,
        *,
        conversation_id: UUID,
        user_id: UUID,
    ) -> tuple[str, list[UUID]] | None:
        """Return (display_name, active_recipient_ids) if user can type, else None."""
        stmt = text(
            """
            SELECT c.type, c.dm_user_low_id, c.dm_user_high_id, u.display_name
            FROM conversations c
            INNER JOIN conversation_members cm
                ON cm.conversation_id = c.id
               AND cm.user_id = :user_id
               AND cm.status = 'active'
            INNER JOIN users u ON u.id = :user_id
            WHERE c.id = :conversation_id
            LIMIT 1
            """
        )
        row = (
            await self._session.execute(
                stmt,
                {"conversation_id": conversation_id, "user_id": user_id},
            )
        ).first()
        if row is None:
            return None

        conv_type = str(row.type)
        display_name = str(row.display_name)
        if conv_type == "dm":
            low_id = row.dm_user_low_id
            high_id = row.dm_user_high_id
            block_stmt = text(
                """
                SELECT 1
                FROM user_blocks ub
                WHERE (ub.blocker_user_id = :low_id AND ub.blocked_user_id = :high_id)
                   OR (ub.blocker_user_id = :high_id AND ub.blocked_user_id = :low_id)
                LIMIT 1
                """
            )
            blocked = (
                await self._session.execute(
                    block_stmt,
                    {"low_id": low_id, "high_id": high_id},
                )
            ).first()
            if blocked is not None:
                return None

        recipients = await self.get_active_member_ids_for_conversation(
            conversation_id=conversation_id
        )
        return display_name, recipients
