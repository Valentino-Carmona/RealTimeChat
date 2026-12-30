from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import cast
from uuid import UUID

from sqlalchemy import ColumnElement, Select, exists, func, or_, select, true, tuple_, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.modules.accounts.infrastructure.models import UserModel
from app.modules.blocking.domain.errors import ConversationBlockedError
from app.modules.blocking.domain.ports import BlockingQueryPort
from app.modules.blocking.infrastructure.models import UserBlockModel
from app.modules.conversations.domain.entities import (
    ParticipantVisibility,
    VisibilityInterval,
    format_message_preview,
    format_system_notice_text,
)
from app.modules.conversations.domain.errors import ConversationUnavailableError
from app.modules.conversations.infrastructure.models import (
    ConversationMemberModel,
    ConversationModel,
    GroupMembershipIntervalModel,
)
from app.modules.messaging.domain.entities import (
    DELETED_MESSAGE_PLACEHOLDER,
    DeleteMessageOutcome,
    EditMessageOutcome,
    MessageDetailsResult,
    MessageReaderEntry,
    MessageRecord,
    MessageSearchMatch,
    MessageSearchResult,
    MessageUnreadMemberEntry,
    QuotedMessageRecord,
    ReceiptStatus,
    ReceiptTransition,
    SendMessageOutcome,
    max_receipt_status,
)
from app.modules.messaging.domain.errors import (
    InvalidQuotedMessageError,
    MessageAlreadyDeletedError,
    MessageDetailsForbiddenError,
    MessageModificationForbiddenError,
    MessageNotFoundError,
    MessageWindowExpiredError,
)
from app.modules.messaging.domain.validators import (
    escape_like_literal,
    is_within_edit_delete_window,
    validate_message_body,
)
from app.modules.messaging.infrastructure.models import MessageModel, MessageReceiptModel

MAX_AFFECTED_REPLY_IDS = 500
RECEIPT_BATCH_SIZE = 1000


def is_message_row_visible_to_viewer(
    *,
    viewer_id: UUID,
    message_seq: int,
    message_created_at: datetime,
    visible_only_to_user_id: UUID | None,
    cleared_at: datetime | None,
    cleared_before_seq: int | None,
    joined_at: datetime | None,
    joined_after_seq: int | None,
    visibility_intervals: tuple[VisibilityInterval, ...] | None = None,
) -> bool:
    if visible_only_to_user_id is not None and visible_only_to_user_id != viewer_id:
        return False
    if cleared_at is not None:
        cleared_seq = cleared_before_seq if cleared_before_seq is not None else 0
        if (message_created_at, message_seq) <= (cleared_at, cleared_seq):
            return False
    if visibility_intervals is not None:
        return any(
            message_seq > iv.start_seq
            and message_created_at >= iv.start_at
            and (iv.end_seq is None or message_seq <= iv.end_seq)
            for iv in visibility_intervals
        )
    return not (
        joined_after_seq is not None
        and joined_at is not None
        and (message_seq <= joined_after_seq or message_created_at < joined_at)
    )


def apply_message_visibility_cutoff[*Ts](
    stmt: Select[*Ts],
    visibility: ParticipantVisibility | None,
    *,
    viewer_id: UUID,
) -> Select[*Ts]:
    """Apply the authoritative per-user visibility, DM clear cutoff, and group interval cutoff.

    Shared seam for feed pagination and in-conversation search (US-34).
    """
    stmt = stmt.where(
        or_(
            MessageModel.visible_only_to_user_id.is_(None),
            MessageModel.visible_only_to_user_id == viewer_id,
        )
    )
    if visibility is None:
        return stmt
    if visibility.cleared_at is not None:
        cleared_before_seq = (
            visibility.cleared_before_seq if visibility.cleared_before_seq is not None else 0
        )
        stmt = stmt.where(
            tuple_(MessageModel.created_at, MessageModel.seq)
            > (visibility.cleared_at, cleared_before_seq)
        )
    if visibility.visibility_intervals is not None:
        interval_exists = exists(
            select(1).where(
                GroupMembershipIntervalModel.conversation_id == MessageModel.conversation_id,
                GroupMembershipIntervalModel.user_id == viewer_id,
                GroupMembershipIntervalModel.is_discarded.is_(False),
                MessageModel.seq > GroupMembershipIntervalModel.start_seq,
                MessageModel.created_at >= GroupMembershipIntervalModel.start_at,
                or_(
                    GroupMembershipIntervalModel.end_seq.is_(None),
                    MessageModel.seq <= GroupMembershipIntervalModel.end_seq,
                ),
            )
        )
        stmt = stmt.where(interval_exists)
    elif visibility.joined_after_seq is not None and visibility.joined_at is not None:
        stmt = stmt.where(
            MessageModel.seq > visibility.joined_after_seq,
            MessageModel.created_at >= visibility.joined_at,
        )
    return stmt


class MessagingRepository:
    def __init__(
        self,
        session: AsyncSession,
        *,
        blocking_queries: BlockingQueryPort,
    ) -> None:
        self._session = session
        self._blocking_queries = blocking_queries

    async def create_message_and_touch_conversation(
        self,
        *,
        conversation_id: UUID,
        sender_id: UUID,
        sender_display_name: str,
        body: str,
        created_at: datetime,
        quoted_message_id: UUID | None = None,
        sender_visibility: ParticipantVisibility | None = None,
    ) -> SendMessageOutcome:
        # Lock the conversation row before inserting so IDENTITY seq and commit order align.
        conv_row = (
            await self._session.execute(
                select(
                    ConversationModel.id,
                    ConversationModel.dm_user_low_id,
                    ConversationModel.dm_user_high_id,
                    ConversationModel.last_message_at,
                )
                .where(ConversationModel.id == conversation_id)
                .with_for_update()
            )
        ).one()

        # Revalidate active membership under the conversation lock to prevent TOCTOU
        # when a concurrent removal or departure completes between service pre-check and lock.
        member_status = (
            await self._session.execute(
                select(ConversationMemberModel.status)
                .where(
                    ConversationMemberModel.conversation_id == conversation_id,
                    ConversationMemberModel.user_id == sender_id,
                )
                .with_for_update(read=True)
            )
        ).scalar_one_or_none()
        if member_status != "active":
            raise MessageModificationForbiddenError()

        quoted_record: QuotedMessageRecord | None = None
        if quoted_message_id is not None:
            quoted_row = (
                await self._session.execute(
                    select(
                        MessageModel.id,
                        MessageModel.seq,
                        MessageModel.sender_id,
                        UserModel.display_name,
                        MessageModel.body,
                        MessageModel.created_at,
                        MessageModel.deleted_at,
                        MessageModel.visible_only_to_user_id,
                        MessageModel.kind,
                    )
                    .join(UserModel, UserModel.id == MessageModel.sender_id)
                    .where(
                        MessageModel.id == quoted_message_id,
                        MessageModel.conversation_id == conversation_id,
                    )
                    .with_for_update(read=True, of=MessageModel)
                )
            ).one_or_none()
            if (
                quoted_row is None
                or quoted_row.deleted_at is not None
                or quoted_row.kind == "system_notice"
            ):
                raise InvalidQuotedMessageError()
            if not is_message_row_visible_to_viewer(
                viewer_id=sender_id,
                message_seq=quoted_row.seq,
                message_created_at=quoted_row.created_at,
                visible_only_to_user_id=quoted_row.visible_only_to_user_id,
                cleared_at=sender_visibility.cleared_at if sender_visibility is not None else None,
                cleared_before_seq=(
                    sender_visibility.cleared_before_seq if sender_visibility is not None else None
                ),
                joined_at=sender_visibility.joined_at if sender_visibility is not None else None,
                joined_after_seq=(
                    sender_visibility.joined_after_seq if sender_visibility is not None else None
                ),
                visibility_intervals=(
                    sender_visibility.visibility_intervals
                    if sender_visibility is not None
                    else None
                ),
            ):
                raise InvalidQuotedMessageError()
            quoted_record = QuotedMessageRecord(
                id=quoted_row.id,
                seq=quoted_row.seq,
                sender_id=quoted_row.sender_id,
                sender_display_name=quoted_row.display_name,
                body_snippet=format_message_preview(quoted_row.body),
                is_deleted=False,
                is_visible_to_viewer=True,
            )

        partner_id: UUID | None = None
        if conv_row.dm_user_low_id is not None and conv_row.dm_user_high_id is not None:
            partner_id = (
                conv_row.dm_user_high_id
                if conv_row.dm_user_low_id == sender_id
                else conv_row.dm_user_low_id
            )

        isolated_to_sender = False
        if partner_id is not None:
            block_state = await self._blocking_queries.get_block_state_between(
                viewer_id=sender_id,
                partner_id=partner_id,
            )
            if block_state.viewer_blocks_partner:
                raise ConversationBlockedError()
            if block_state.partner_blocks_viewer:
                isolated_to_sender = True

        if isolated_to_sender:
            sender_bounds = (
                await self._session.execute(
                    select(
                        ConversationMemberModel.cleared_at,
                        ConversationMemberModel.joined_at,
                    ).where(
                        ConversationMemberModel.conversation_id == conversation_id,
                        ConversationMemberModel.user_id == sender_id,
                    )
                )
            ).one_or_none()
            candidates = [created_at, datetime.now(UTC)]
            if conv_row.last_message_at is not None:
                candidates.append(conv_row.last_message_at)
            if sender_bounds is not None:
                if sender_bounds.cleared_at is not None:
                    candidates.append(sender_bounds.cleared_at)
                if sender_bounds.joined_at is not None:
                    candidates.append(sender_bounds.joined_at)
            effective_created_at = max(candidates)

            model = MessageModel(
                conversation_id=conversation_id,
                sender_id=sender_id,
                body=body,
                created_at=effective_created_at,
                visible_only_to_user_id=sender_id,
                quoted_message_id=quoted_message_id,
            )
            self._session.add(model)
            await self._session.flush()

            await self._session.execute(
                update(ConversationMemberModel)
                .where(
                    ConversationMemberModel.conversation_id == conversation_id,
                    ConversationMemberModel.user_id == sender_id,
                )
                .values(
                    is_hidden=False,
                    last_isolated_message_at=func.greatest(
                        func.coalesce(
                            ConversationMemberModel.last_isolated_message_at,
                            effective_created_at,
                        ),
                        ConversationMemberModel.joined_at,
                        effective_created_at,
                    ),
                )
            )
        else:
            member_bounds = (
                await self._session.execute(
                    select(
                        func.max(ConversationMemberModel.cleared_at),
                        func.max(ConversationMemberModel.joined_at),
                    ).where(ConversationMemberModel.conversation_id == conversation_id)
                )
            ).one()
            max_cleared_at, max_joined_at = member_bounds
            candidates = [created_at, datetime.now(UTC)]
            if conv_row.last_message_at is not None:
                candidates.append(conv_row.last_message_at)
            if max_cleared_at is not None:
                candidates.append(max_cleared_at)
            if max_joined_at is not None:
                candidates.append(max_joined_at)
            effective_created_at = max(candidates)

            model = MessageModel(
                conversation_id=conversation_id,
                sender_id=sender_id,
                body=body,
                created_at=effective_created_at,
                quoted_message_id=quoted_message_id,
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
            # Restricted strictly to DMs so active group messages never un-hide
            # sidebar-removed departed group members.
            if partner_id is not None:
                await self._session.execute(
                    update(ConversationMemberModel)
                    .where(
                        ConversationMemberModel.conversation_id == conversation_id,
                        ConversationMemberModel.is_hidden.is_(True),
                    )
                    .values(is_hidden=False)
                )

        record = MessageRecord(
            id=model.id,
            seq=model.seq,
            conversation_id=model.conversation_id,
            sender_id=model.sender_id,
            sender_display_name=sender_display_name,
            body=model.body,
            created_at=model.created_at,
            quoted_message=quoted_record,
            receipt_status="sent",
        )
        return SendMessageOutcome(record=record, isolated_to_sender=isolated_to_sender)

    async def list_messages_page(
        self,
        *,
        conversation_id: UUID,
        limit: int,
        before: tuple[datetime, int] | None,
        visibility: ParticipantVisibility | None = None,
        viewer_id: UUID,
    ) -> tuple[list[MessageRecord], bool]:
        quoted_msg = aliased(MessageModel, name="quoted_msg")
        quoted_sender = aliased(UserModel, name="quoted_sender")
        target_user = aliased(UserModel, name="target_user")
        stmt = (
            select(
                MessageModel.id,
                MessageModel.seq,
                MessageModel.conversation_id,
                MessageModel.sender_id,
                UserModel.display_name,
                MessageModel.body,
                MessageModel.created_at,
                MessageModel.edited_at,
                MessageModel.deleted_at,
                MessageModel.kind,
                MessageModel.receipt_status,
                MessageModel.system_notice_type,
                MessageModel.system_new_group_name,
                MessageModel.system_target_user_id,
                target_user.display_name.label("system_target_display_name"),
                quoted_msg.id.label("quoted_id"),
                quoted_msg.seq.label("quoted_seq"),
                quoted_msg.sender_id.label("quoted_sender_id"),
                quoted_sender.display_name.label("quoted_sender_display_name"),
                quoted_msg.body.label("quoted_body"),
                quoted_msg.created_at.label("quoted_created_at"),
                quoted_msg.deleted_at.label("quoted_deleted_at"),
                quoted_msg.visible_only_to_user_id.label("quoted_visible_only_to_user_id"),
            )
            .join(UserModel, UserModel.id == MessageModel.sender_id)
            .outerjoin(target_user, target_user.id == MessageModel.system_target_user_id)
            .outerjoin(
                quoted_msg,
                (quoted_msg.id == MessageModel.quoted_message_id)
                & (quoted_msg.conversation_id == MessageModel.conversation_id),
            )
            .outerjoin(quoted_sender, quoted_sender.id == quoted_msg.sender_id)
            .where(MessageModel.conversation_id == conversation_id)
        )
        stmt = apply_message_visibility_cutoff(stmt, visibility, viewer_id=viewer_id)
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

        items: list[MessageRecord] = []
        for row in page_rows:
            quoted_record: QuotedMessageRecord | None = None
            if row.quoted_id is not None:
                is_quoted_deleted = row.quoted_deleted_at is not None
                is_visible = is_message_row_visible_to_viewer(
                    viewer_id=viewer_id,
                    message_seq=row.quoted_seq,
                    message_created_at=row.quoted_created_at,
                    visible_only_to_user_id=row.quoted_visible_only_to_user_id,
                    cleared_at=visibility.cleared_at if visibility is not None else None,
                    cleared_before_seq=(
                        visibility.cleared_before_seq if visibility is not None else None
                    ),
                    joined_at=visibility.joined_at if visibility is not None else None,
                    joined_after_seq=(
                        visibility.joined_after_seq if visibility is not None else None
                    ),
                    visibility_intervals=(
                        visibility.visibility_intervals if visibility is not None else None
                    ),
                )
                quoted_snippet = (
                    None
                    if (is_quoted_deleted or not is_visible)
                    else format_message_preview(row.quoted_body)
                )
                quoted_record = QuotedMessageRecord(
                    id=row.quoted_id,
                    seq=row.quoted_seq,
                    sender_id=row.quoted_sender_id if is_visible else None,
                    sender_display_name=row.quoted_sender_display_name if is_visible else None,
                    body_snippet=quoted_snippet,
                    is_deleted=is_quoted_deleted if is_visible else None,
                    is_visible_to_viewer=is_visible,
                )

            if row.kind == "system_notice":
                body_text = format_system_notice_text(
                    notice_type=row.system_notice_type,
                    actor_display_name=row.display_name,
                    target_display_name=row.system_target_display_name,
                    new_group_name=row.system_new_group_name,
                    actor_user_id=row.sender_id,
                    target_user_id=row.system_target_user_id,
                    fallback_body=row.body,
                )
            elif row.deleted_at is not None:
                body_text = DELETED_MESSAGE_PLACEHOLDER
            else:
                body_text = row.body

            items.append(
                MessageRecord(
                    id=row.id,
                    seq=row.seq,
                    conversation_id=row.conversation_id,
                    sender_id=row.sender_id,
                    sender_display_name=row.display_name,
                    body=body_text,
                    created_at=row.created_at,
                    edited_at=row.edited_at,
                    deleted_at=row.deleted_at,
                    quoted_message=quoted_record,
                    kind="system_notice" if row.kind == "system_notice" else "user_message",
                    system_notice_type=row.system_notice_type,
                    receipt_status=(
                        None
                        if row.kind == "system_notice" or row.deleted_at is not None
                        else cast(ReceiptStatus, row.receipt_status)
                    ),
                )
            )
        return items, has_more

    async def get_message_visibility_meta(
        self, message_id: UUID
    ) -> tuple[datetime, UUID | None] | None:
        row = (
            await self._session.execute(
                select(MessageModel.created_at, MessageModel.visible_only_to_user_id).where(
                    MessageModel.id == message_id
                )
            )
        ).one_or_none()
        if row is None:
            return None
        return (row.created_at, row.visible_only_to_user_id)

    async def _load_group_intervals_by_user(
        self,
        *,
        conversation_id: UUID,
        user_ids: list[UUID],
    ) -> dict[UUID, tuple[VisibilityInterval, ...]]:
        if not user_ids:
            return {}
        interval_rows = (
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
        for iv_row in interval_rows:
            grouped[iv_row.user_id].append(
                VisibilityInterval(
                    start_seq=iv_row.start_seq,
                    start_at=iv_row.start_at,
                    end_seq=iv_row.end_seq,
                )
            )
        return {uid: tuple(items) for uid, items in grouped.items()}

    async def _resolve_latest_for_viewers(
        self,
        *,
        conversation_id: UUID,
        message_id: UUID,
        message_created_at: datetime,
        message_seq: int,
        isolated_to_sender: bool,
        sender_id: UUID,
    ) -> tuple[tuple[UUID, ...], frozenset[UUID]]:
        conv_type = (
            await self._session.execute(
                select(ConversationModel.type).where(ConversationModel.id == conversation_id)
            )
        ).scalar_one()
        is_group = conv_type == "group"

        member_visibility_cond: ColumnElement[bool]
        if is_group:
            member_visibility_cond = exists(
                select(1)
                .where(
                    GroupMembershipIntervalModel.conversation_id == conversation_id,
                    GroupMembershipIntervalModel.user_id == ConversationMemberModel.user_id,
                    GroupMembershipIntervalModel.is_discarded.is_(False),
                    MessageModel.seq > GroupMembershipIntervalModel.start_seq,
                    MessageModel.created_at >= GroupMembershipIntervalModel.start_at,
                    or_(
                        GroupMembershipIntervalModel.end_seq.is_(None),
                        MessageModel.seq <= GroupMembershipIntervalModel.end_seq,
                    ),
                )
                .correlate(ConversationMemberModel, MessageModel)
            )
        else:
            member_visibility_cond = or_(
                ConversationMemberModel.joined_after_seq.is_(None),
                (MessageModel.seq > ConversationMemberModel.joined_after_seq)
                & (MessageModel.created_at >= ConversationMemberModel.joined_at),
            )

        latest_subquery = (
            select(MessageModel.id)
            .where(MessageModel.conversation_id == conversation_id)
            .where(
                or_(
                    MessageModel.visible_only_to_user_id.is_(None),
                    MessageModel.visible_only_to_user_id == ConversationMemberModel.user_id,
                )
            )
            .where(
                or_(
                    ConversationMemberModel.cleared_at.is_(None),
                    tuple_(MessageModel.created_at, MessageModel.seq)
                    > tuple_(
                        ConversationMemberModel.cleared_at,
                        func.coalesce(ConversationMemberModel.cleared_before_seq, 0),
                    ),
                )
            )
            .where(member_visibility_cond)
            .order_by(MessageModel.created_at.desc(), MessageModel.seq.desc())
            .limit(1)
            .lateral("latest_msg")
        )
        member_rows = (
            await self._session.execute(
                select(
                    ConversationMemberModel.user_id,
                    ConversationMemberModel.cleared_at,
                    ConversationMemberModel.cleared_before_seq,
                    ConversationMemberModel.joined_at,
                    ConversationMemberModel.joined_after_seq,
                    latest_subquery.c.id.label("latest_message_id"),
                )
                .outerjoin(latest_subquery, true())
                .where(
                    ConversationMemberModel.conversation_id == conversation_id,
                    ConversationMemberModel.status == "active",
                )
            )
        ).all()
        intervals_by_user: dict[UUID, tuple[VisibilityInterval, ...]] = {}
        if is_group and member_rows:
            intervals_by_user = await self._load_group_intervals_by_user(
                conversation_id=conversation_id,
                user_ids=[m.user_id for m in member_rows],
            )
        recipient_ids: list[UUID] = []
        latest_for_viewers: set[UUID] = set()
        for member in member_rows:
            viewer_id: UUID = member.user_id
            if isolated_to_sender and viewer_id != sender_id:
                continue
            if not is_message_row_visible_to_viewer(
                viewer_id=viewer_id,
                message_seq=message_seq,
                message_created_at=message_created_at,
                visible_only_to_user_id=sender_id if isolated_to_sender else None,
                cleared_at=member.cleared_at,
                cleared_before_seq=member.cleared_before_seq,
                joined_at=member.joined_at,
                joined_after_seq=member.joined_after_seq,
                visibility_intervals=intervals_by_user.get(viewer_id) if is_group else None,
            ):
                continue
            recipient_ids.append(viewer_id)
            if member.latest_message_id == message_id:
                latest_for_viewers.add(viewer_id)
        return tuple(recipient_ids), frozenset(latest_for_viewers)

    async def _load_quoted_message_for_viewer(
        self,
        *,
        conversation_id: UUID,
        quoted_message_id: UUID | None,
        viewer_id: UUID,
        visibility: ParticipantVisibility,
    ) -> QuotedMessageRecord | None:
        if quoted_message_id is None:
            return None
        quoted_row = (
            await self._session.execute(
                select(
                    MessageModel.id,
                    MessageModel.seq,
                    MessageModel.sender_id,
                    UserModel.display_name,
                    MessageModel.body,
                    MessageModel.created_at,
                    MessageModel.deleted_at,
                    MessageModel.visible_only_to_user_id,
                )
                .join(UserModel, UserModel.id == MessageModel.sender_id)
                .where(
                    MessageModel.id == quoted_message_id,
                    MessageModel.conversation_id == conversation_id,
                )
            )
        ).one_or_none()
        if quoted_row is None:
            return None
        is_quoted_deleted = quoted_row.deleted_at is not None
        is_visible = is_message_row_visible_to_viewer(
            viewer_id=viewer_id,
            message_seq=quoted_row.seq,
            message_created_at=quoted_row.created_at,
            visible_only_to_user_id=quoted_row.visible_only_to_user_id,
            cleared_at=visibility.cleared_at,
            cleared_before_seq=visibility.cleared_before_seq,
            joined_at=visibility.joined_at,
            joined_after_seq=visibility.joined_after_seq,
            visibility_intervals=visibility.visibility_intervals,
        )
        quoted_snippet = (
            None
            if (is_quoted_deleted or not is_visible)
            else format_message_preview(quoted_row.body)
        )
        return QuotedMessageRecord(
            id=quoted_row.id,
            seq=quoted_row.seq,
            sender_id=quoted_row.sender_id if is_visible else None,
            sender_display_name=quoted_row.display_name if is_visible else None,
            body_snippet=quoted_snippet,
            is_deleted=is_quoted_deleted if is_visible else None,
            is_visible_to_viewer=is_visible,
        )

    async def _lock_and_validate_modification(
        self,
        *,
        conversation_id: UUID,
        message_id: UUID,
        viewer_id: UUID,
        visibility: ParticipantVisibility,
        server_now_utc: datetime,
    ) -> tuple[
        UUID,
        int,
        UUID,
        str,
        datetime,
        datetime | None,
        str,
        bool,
        UUID | None,
        ReceiptStatus,
    ]:
        # Canonical lock order: conversations -> conversation_members -> messages.
        # FOR SHARE serializes against concurrent removal/departure (FOR UPDATE) without
        # unnecessarily serializing independent message edits/deletes.
        conv_row = (
            await self._session.execute(
                select(
                    ConversationModel.dm_user_low_id,
                    ConversationModel.dm_user_high_id,
                )
                .where(ConversationModel.id == conversation_id)
                .with_for_update(read=True)
            )
        ).one()

        member_status = (
            await self._session.execute(
                select(ConversationMemberModel.status)
                .where(
                    ConversationMemberModel.conversation_id == conversation_id,
                    ConversationMemberModel.user_id == viewer_id,
                )
                .with_for_update(read=True)
            )
        ).scalar_one_or_none()
        if member_status != "active":
            raise MessageModificationForbiddenError()

        row = (
            await self._session.execute(
                select(
                    MessageModel.id,
                    MessageModel.seq,
                    MessageModel.conversation_id,
                    MessageModel.sender_id,
                    MessageModel.body,
                    MessageModel.created_at,
                    MessageModel.edited_at,
                    MessageModel.deleted_at,
                    MessageModel.visible_only_to_user_id,
                    MessageModel.quoted_message_id,
                    MessageModel.kind,
                    MessageModel.receipt_status,
                    UserModel.display_name,
                )
                .join(UserModel, UserModel.id == MessageModel.sender_id)
                .where(
                    MessageModel.id == message_id,
                    MessageModel.conversation_id == conversation_id,
                )
                .with_for_update(of=MessageModel)
            )
        ).one_or_none()
        if row is None:
            raise MessageNotFoundError()

        if row.kind == "system_notice":
            raise MessageModificationForbiddenError()

        if not is_message_row_visible_to_viewer(
            viewer_id=viewer_id,
            message_seq=row.seq,
            message_created_at=row.created_at,
            visible_only_to_user_id=row.visible_only_to_user_id,
            cleared_at=visibility.cleared_at,
            cleared_before_seq=visibility.cleared_before_seq,
            joined_at=visibility.joined_at,
            joined_after_seq=visibility.joined_after_seq,
            visibility_intervals=visibility.visibility_intervals,
        ):
            raise MessageNotFoundError()

        if row.sender_id != viewer_id:
            raise MessageModificationForbiddenError()

        if conv_row.dm_user_low_id is not None and conv_row.dm_user_high_id is not None:
            partner_id = (
                conv_row.dm_user_high_id
                if conv_row.dm_user_low_id == viewer_id
                else conv_row.dm_user_low_id
            )
            is_blocked = await self._blocking_queries.is_blocked_between(
                user_a_id=viewer_id,
                user_b_id=partner_id,
            )
            if is_blocked:
                raise MessageModificationForbiddenError()

        if row.deleted_at is not None:
            raise MessageAlreadyDeletedError()

        if not is_within_edit_delete_window(row.created_at, server_now_utc):
            raise MessageWindowExpiredError()

        isolated_to_sender = row.visible_only_to_user_id is not None
        return (
            row.id,
            row.seq,
            row.sender_id,
            row.body,
            row.created_at,
            row.edited_at,
            row.display_name,
            isolated_to_sender,
            row.quoted_message_id,
            cast(ReceiptStatus, row.receipt_status),
        )

    async def _resolve_affected_reply_ids_by_viewer(
        self,
        *,
        conversation_id: UUID,
        message_id: UUID,
        recipient_ids: tuple[UUID, ...],
        max_replies: int = MAX_AFFECTED_REPLY_IDS,
    ) -> dict[UUID, tuple[UUID, ...]]:
        if not recipient_ids:
            return {}
        member_rows = (
            await self._session.execute(
                select(
                    ConversationMemberModel.user_id,
                    ConversationMemberModel.cleared_at,
                    ConversationMemberModel.cleared_before_seq,
                    ConversationMemberModel.joined_at,
                    ConversationMemberModel.joined_after_seq,
                ).where(
                    ConversationMemberModel.conversation_id == conversation_id,
                    ConversationMemberModel.user_id.in_(recipient_ids),
                )
            )
        ).all()
        reply_rows = (
            await self._session.execute(
                select(
                    MessageModel.id,
                    MessageModel.seq,
                    MessageModel.created_at,
                    MessageModel.visible_only_to_user_id,
                )
                .where(
                    MessageModel.conversation_id == conversation_id,
                    MessageModel.quoted_message_id == message_id,
                )
                .order_by(MessageModel.created_at.desc(), MessageModel.seq.desc())
                .limit(max_replies)
            )
        ).all()
        member_by_id = {row.user_id: row for row in member_rows}
        conv_type = (
            await self._session.execute(
                select(ConversationModel.type).where(ConversationModel.id == conversation_id)
            )
        ).scalar_one()
        is_group = conv_type == "group"
        intervals_by_user = (
            await self._load_group_intervals_by_user(
                conversation_id=conversation_id,
                user_ids=list(recipient_ids),
            )
            if is_group
            else {}
        )
        per_viewer: dict[UUID, tuple[UUID, ...]] = {}
        for viewer_id in recipient_ids:
            member = member_by_id.get(viewer_id)
            cleared_at = member.cleared_at if member is not None else None
            cleared_before_seq = member.cleared_before_seq if member is not None else None
            joined_at = member.joined_at if member is not None else None
            joined_after_seq = member.joined_after_seq if member is not None else None
            visible_ids: list[UUID] = []
            for reply in reply_rows:
                if not is_message_row_visible_to_viewer(
                    viewer_id=viewer_id,
                    message_seq=reply.seq,
                    message_created_at=reply.created_at,
                    visible_only_to_user_id=reply.visible_only_to_user_id,
                    cleared_at=cleared_at,
                    cleared_before_seq=cleared_before_seq,
                    joined_at=joined_at,
                    joined_after_seq=joined_after_seq,
                    visibility_intervals=intervals_by_user.get(viewer_id) if is_group else None,
                ):
                    continue
                visible_ids.append(reply.id)
            per_viewer[viewer_id] = tuple(visible_ids)
        return per_viewer

    async def edit_message(
        self,
        *,
        conversation_id: UUID,
        message_id: UUID,
        viewer_id: UUID,
        visibility: ParticipantVisibility,
        raw_body: str,
        server_now_utc: datetime,
    ) -> tuple[EditMessageOutcome, tuple[UUID, ...]]:
        (
            row_id,
            row_seq,
            row_sender_id,
            row_body,
            row_created_at,
            row_edited_at,
            row_display_name,
            isolated_to_sender,
            row_quoted_message_id,
            row_receipt_status,
        ) = await self._lock_and_validate_modification(
            conversation_id=conversation_id,
            message_id=message_id,
            viewer_id=viewer_id,
            visibility=visibility,
            server_now_utc=server_now_utc,
        )

        normalized_body = validate_message_body(raw_body)
        quoted_record = await self._load_quoted_message_for_viewer(
            conversation_id=conversation_id,
            quoted_message_id=row_quoted_message_id,
            viewer_id=viewer_id,
            visibility=visibility,
        )

        if normalized_body == row_body:
            record = MessageRecord(
                id=row_id,
                seq=row_seq,
                conversation_id=conversation_id,
                sender_id=row_sender_id,
                sender_display_name=row_display_name,
                body=row_body,
                created_at=row_created_at,
                edited_at=row_edited_at,
                deleted_at=None,
                quoted_message=quoted_record,
                receipt_status=row_receipt_status,
            )
            return (
                EditMessageOutcome(
                    record=record,
                    changed=False,
                    affected_reply_ids=(),
                    isolated_to_sender=isolated_to_sender,
                    latest_for_viewer_ids=frozenset(),
                ),
                (),
            )

        effective_edited_at = max(server_now_utc, row_created_at)
        await self._session.execute(
            update(MessageModel)
            .where(MessageModel.id == message_id)
            .values(body=normalized_body, edited_at=effective_edited_at)
        )

        recipient_ids, latest_for_viewers = await self._resolve_latest_for_viewers(
            conversation_id=conversation_id,
            message_id=message_id,
            message_created_at=row_created_at,
            message_seq=row_seq,
            isolated_to_sender=isolated_to_sender,
            sender_id=viewer_id,
        )
        affected_by_viewer = await self._resolve_affected_reply_ids_by_viewer(
            conversation_id=conversation_id,
            message_id=message_id,
            recipient_ids=recipient_ids,
        )
        affected_reply_ids = affected_by_viewer.get(viewer_id, ())

        record = MessageRecord(
            id=row_id,
            seq=row_seq,
            conversation_id=conversation_id,
            sender_id=row_sender_id,
            sender_display_name=row_display_name,
            body=normalized_body,
            created_at=row_created_at,
            edited_at=effective_edited_at,
            deleted_at=None,
            quoted_message=quoted_record,
            receipt_status=row_receipt_status,
        )
        return (
            EditMessageOutcome(
                record=record,
                changed=True,
                affected_reply_ids=affected_reply_ids,
                isolated_to_sender=isolated_to_sender,
                latest_for_viewer_ids=latest_for_viewers,
                affected_reply_ids_by_viewer=affected_by_viewer,
            ),
            recipient_ids,
        )

    async def delete_message(
        self,
        *,
        conversation_id: UUID,
        message_id: UUID,
        viewer_id: UUID,
        visibility: ParticipantVisibility,
        server_now_utc: datetime,
    ) -> tuple[DeleteMessageOutcome, tuple[UUID, ...]]:
        (
            row_id,
            row_seq,
            _row_sender_id,
            _row_body,
            row_created_at,
            _row_edited_at,
            _row_display_name,
            isolated_to_sender,
            _row_quoted_message_id,
            _row_receipt_status,
        ) = await self._lock_and_validate_modification(
            conversation_id=conversation_id,
            message_id=message_id,
            viewer_id=viewer_id,
            visibility=visibility,
            server_now_utc=server_now_utc,
        )

        effective_deleted_at = max(server_now_utc, row_created_at)
        await self._session.execute(
            update(MessageModel)
            .where(MessageModel.id == message_id)
            .values(body="", edited_at=None, deleted_at=effective_deleted_at)
        )

        recipient_ids, latest_for_viewers = await self._resolve_latest_for_viewers(
            conversation_id=conversation_id,
            message_id=message_id,
            message_created_at=row_created_at,
            message_seq=row_seq,
            isolated_to_sender=isolated_to_sender,
            sender_id=viewer_id,
        )
        affected_by_viewer = await self._resolve_affected_reply_ids_by_viewer(
            conversation_id=conversation_id,
            message_id=message_id,
            recipient_ids=recipient_ids,
        )
        affected_reply_ids = affected_by_viewer.get(viewer_id, ())

        return (
            DeleteMessageOutcome(
                message_id=row_id,
                seq=row_seq,
                conversation_id=conversation_id,
                deleted_at=effective_deleted_at,
                affected_reply_ids=affected_reply_ids,
                isolated_to_sender=isolated_to_sender,
                latest_for_viewer_ids=latest_for_viewers,
                affected_reply_ids_by_viewer=affected_by_viewer,
            ),
            recipient_ids,
        )

    async def search_messages(
        self,
        *,
        conversation_id: UUID,
        viewer_id: UUID,
        visibility: ParticipantVisibility,
        query: str,
        max_matches: int = 500,
    ) -> MessageSearchResult:
        escaped_pattern = f"%{escape_like_literal(query)}%"
        base_stmt = select(
            MessageModel.id,
            MessageModel.seq,
            MessageModel.created_at,
        ).where(
            MessageModel.conversation_id == conversation_id,
            MessageModel.kind == "user_message",
            MessageModel.deleted_at.is_(None),
            func.lower(MessageModel.body).like(func.lower(escaped_pattern), escape="\\"),
        )
        base_stmt = apply_message_visibility_cutoff(base_stmt, visibility, viewer_id=viewer_id)

        rows = (
            await self._session.execute(
                base_stmt.order_by(MessageModel.created_at.desc(), MessageModel.seq.desc()).limit(
                    max_matches + 1
                )
            )
        ).all()

        truncated = len(rows) > max_matches
        match_rows = rows[:max_matches] if truncated else rows
        total_matches = len(match_rows)

        matches = [
            MessageSearchMatch(id=row.id, seq=row.seq, created_at=row.created_at)
            for row in match_rows
        ]
        return MessageSearchResult(
            query=query,
            total_matches=total_matches,
            matches=matches,
            truncated=truncated,
        )

    async def _compute_group_receipt_candidate(
        self,
        *,
        conversation_id: UUID,
        message_id: UUID,
        message_seq: int,
        message_created_at: datetime,
        sender_id: UUID,
    ) -> tuple[int, int, int]:
        """Return (total_eligible, delivered_count, read_count) for a group message over E(m)."""
        eligible_exists = exists(
            select(1).where(
                GroupMembershipIntervalModel.conversation_id
                == ConversationMemberModel.conversation_id,
                GroupMembershipIntervalModel.user_id == ConversationMemberModel.user_id,
                GroupMembershipIntervalModel.is_discarded.is_(False),
                message_seq > GroupMembershipIntervalModel.start_seq,
                message_created_at >= GroupMembershipIntervalModel.start_at,
                or_(
                    GroupMembershipIntervalModel.end_seq.is_(None),
                    message_seq <= GroupMembershipIntervalModel.end_seq,
                ),
            )
        )
        row = (
            await self._session.execute(
                select(
                    func.count(ConversationMemberModel.user_id).label("total"),
                    func.count(MessageReceiptModel.delivered_at).label("delivered"),
                    func.count(MessageReceiptModel.read_at).label("read"),
                )
                .select_from(ConversationMemberModel)
                .outerjoin(
                    MessageReceiptModel,
                    (MessageReceiptModel.message_id == message_id)
                    & (MessageReceiptModel.recipient_user_id == ConversationMemberModel.user_id),
                )
                .where(
                    ConversationMemberModel.conversation_id == conversation_id,
                    ConversationMemberModel.status == "active",
                    ConversationMemberModel.user_id != sender_id,
                    eligible_exists,
                )
            )
        ).one()
        return (int(row.total), int(row.delivered), int(row.read))

    async def _recalculate_group_message_status(
        self,
        *,
        conversation_id: UUID,
        message_id: UUID,
        message_seq: int,
        message_created_at: datetime,
        sender_id: UUID,
        current_status: ReceiptStatus,
    ) -> tuple[bool, ReceiptStatus]:
        locked_status_raw = (
            await self._session.execute(
                select(MessageModel.receipt_status)
                .where(MessageModel.id == message_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if locked_status_raw is None:
            return False, current_status
        effective_current = cast(ReceiptStatus, locked_status_raw)

        total, delivered, read = await self._compute_group_receipt_candidate(
            conversation_id=conversation_id,
            message_id=message_id,
            message_seq=message_seq,
            message_created_at=message_created_at,
            sender_id=sender_id,
        )
        if total == 0:
            return False, effective_current

    async def _recalculate_group_messages_status_batch(
        self,
        message_ids: Sequence[UUID],
    ) -> dict[UUID, tuple[bool, ReceiptStatus]]:
        if not message_ids:
            return {}
        results: dict[UUID, tuple[bool, ReceiptStatus]] = {}
        unique_ids = sorted(set(message_ids))
        for start in range(0, len(unique_ids), RECEIPT_BATCH_SIZE):
            chunk = unique_ids[start : start + RECEIPT_BATCH_SIZE]
            locked_rows = (
                await self._session.execute(
                    select(MessageModel.id, MessageModel.receipt_status)
                    .where(MessageModel.id.in_(chunk))
                    .order_by(MessageModel.id.asc())
                    .with_for_update()
                )
            ).all()
            if not locked_rows:
                continue
            current_by_id: dict[UUID, ReceiptStatus] = {
                row.id: cast(ReceiptStatus, row.receipt_status) for row in locked_rows
            }
            locked_ids = list(current_by_id.keys())

            eligible_exists = exists(
                select(1).where(
                    GroupMembershipIntervalModel.conversation_id
                    == ConversationMemberModel.conversation_id,
                    GroupMembershipIntervalModel.user_id == ConversationMemberModel.user_id,
                    GroupMembershipIntervalModel.is_discarded.is_(False),
                    MessageModel.seq > GroupMembershipIntervalModel.start_seq,
                    MessageModel.created_at >= GroupMembershipIntervalModel.start_at,
                    or_(
                        GroupMembershipIntervalModel.end_seq.is_(None),
                        MessageModel.seq <= GroupMembershipIntervalModel.end_seq,
                    ),
                )
            )
            agg_rows = (
                await self._session.execute(
                    select(
                        MessageModel.id.label("message_id"),
                        func.count(ConversationMemberModel.user_id).label("total"),
                        func.count(MessageReceiptModel.delivered_at).label("delivered"),
                        func.count(MessageReceiptModel.read_at).label("read"),
                    )
                    .select_from(MessageModel)
                    .join(
                        ConversationMemberModel,
                        (ConversationMemberModel.conversation_id == MessageModel.conversation_id)
                        & (ConversationMemberModel.status == "active")
                        & (ConversationMemberModel.user_id != MessageModel.sender_id),
                    )
                    .outerjoin(
                        MessageReceiptModel,
                        (MessageReceiptModel.message_id == MessageModel.id)
                        & (
                            MessageReceiptModel.recipient_user_id
                            == ConversationMemberModel.user_id
                        ),
                    )
                    .where(
                        MessageModel.id.in_(locked_ids),
                        eligible_exists,
                    )
                    .group_by(MessageModel.id)
                )
            ).all()

            to_read: list[UUID] = []
            to_delivered: list[UUID] = []
            for msg_id, cur in current_by_id.items():
                results[msg_id] = (False, cur)

            for agg in agg_rows:
                msg_id = agg.message_id
                cur = current_by_id[msg_id]
                total = int(agg.total)
                delivered = int(agg.delivered)
                read = int(agg.read)
                if total == 0:
                    continue
                if read == total:
                    candidate: ReceiptStatus = "read"
                elif delivered == total:
                    candidate = "delivered"
                else:
                    candidate = "sent"
                new_status = max_receipt_status(cur, candidate)
                if new_status != cur:
                    if new_status == "read":
                        to_read.append(msg_id)
                    elif new_status == "delivered":
                        to_delivered.append(msg_id)

            if to_read:
                updated_read_ids = (
                    await self._session.execute(
                        update(MessageModel)
                        .where(
                            MessageModel.id.in_(to_read),
                            MessageModel.receipt_status != "read",
                        )
                        .values(receipt_status="read")
                        .returning(MessageModel.id)
                    )
                ).scalars().all()
                for msg_id in updated_read_ids:
                    results[msg_id] = (True, "read")

            if to_delivered:
                updated_deliv_ids = (
                    await self._session.execute(
                        update(MessageModel)
                        .where(
                            MessageModel.id.in_(to_delivered),
                            MessageModel.receipt_status == "sent",
                        )
                        .values(receipt_status="delivered")
                        .returning(MessageModel.id)
                    )
                ).scalars().all()
                for msg_id in updated_deliv_ids:
                    results[msg_id] = (True, "delivered")

        return results
        candidate: ReceiptStatus
        if read == total:
            candidate = "read"
        elif delivered == total:
            candidate = "delivered"
        else:
            candidate = "sent"
        new_status = max_receipt_status(effective_current, candidate)
        if new_status != effective_current:
            updated_id = (
                await self._session.execute(
                    update(MessageModel)
                    .where(
                        MessageModel.id == message_id,
                        MessageModel.receipt_status == effective_current,
                    )
                    .values(receipt_status=new_status)
                    .returning(MessageModel.id)
                )
            ).scalar_one_or_none()
            return (updated_id is not None), new_status
        return False, effective_current

    async def _recalculate_group_messages_status_batch(
        self,
        message_ids: Sequence[UUID],
    ) -> dict[UUID, tuple[bool, ReceiptStatus]]:
        if not message_ids:
            return {}
        results: dict[UUID, tuple[bool, ReceiptStatus]] = {}
        unique_ids = sorted(set(message_ids))
        for start in range(0, len(unique_ids), RECEIPT_BATCH_SIZE):
            chunk = unique_ids[start : start + RECEIPT_BATCH_SIZE]
            locked_rows = (
                await self._session.execute(
                    select(MessageModel.id, MessageModel.receipt_status)
                    .where(MessageModel.id.in_(chunk))
                    .order_by(MessageModel.id.asc())
                    .with_for_update()
                )
            ).all()
            if not locked_rows:
                continue
            current_by_id: dict[UUID, ReceiptStatus] = {
                row.id: cast(ReceiptStatus, row.receipt_status) for row in locked_rows
            }
            locked_ids = list(current_by_id.keys())

            eligible_exists = exists(
                select(1).where(
                    GroupMembershipIntervalModel.conversation_id
                    == ConversationMemberModel.conversation_id,
                    GroupMembershipIntervalModel.user_id == ConversationMemberModel.user_id,
                    GroupMembershipIntervalModel.is_discarded.is_(False),
                    MessageModel.seq > GroupMembershipIntervalModel.start_seq,
                    MessageModel.created_at >= GroupMembershipIntervalModel.start_at,
                    or_(
                        GroupMembershipIntervalModel.end_seq.is_(None),
                        MessageModel.seq <= GroupMembershipIntervalModel.end_seq,
                    ),
                )
            )
            agg_rows = (
                await self._session.execute(
                    select(
                        MessageModel.id.label("message_id"),
                        func.count(ConversationMemberModel.user_id).label("total"),
                        func.count(MessageReceiptModel.delivered_at).label("delivered"),
                        func.count(MessageReceiptModel.read_at).label("read"),
                    )
                    .select_from(MessageModel)
                    .join(
                        ConversationMemberModel,
                        (ConversationMemberModel.conversation_id == MessageModel.conversation_id)
                        & (ConversationMemberModel.status == "active")
                        & (ConversationMemberModel.user_id != MessageModel.sender_id),
                    )
                    .outerjoin(
                        MessageReceiptModel,
                        (MessageReceiptModel.message_id == MessageModel.id)
                        & (
                            MessageReceiptModel.recipient_user_id
                            == ConversationMemberModel.user_id
                        ),
                    )
                    .where(
                        MessageModel.id.in_(locked_ids),
                        eligible_exists,
                    )
                    .group_by(MessageModel.id)
                )
            ).all()

            to_read: list[UUID] = []
            to_delivered: list[UUID] = []
            for msg_id, cur in current_by_id.items():
                results[msg_id] = (False, cur)

            for agg in agg_rows:
                msg_id = agg.message_id
                cur = current_by_id[msg_id]
                total = int(agg.total)
                delivered = int(agg.delivered)
                read = int(agg.read)
                if total == 0:
                    continue
                if read == total:
                    candidate: ReceiptStatus = "read"
                elif delivered == total:
                    candidate = "delivered"
                else:
                    candidate = "sent"
                new_status = max_receipt_status(cur, candidate)
                if new_status != cur:
                    if new_status == "read":
                        to_read.append(msg_id)
                    elif new_status == "delivered":
                        to_delivered.append(msg_id)

            if to_read:
                updated_read_ids = (
                    await self._session.execute(
                        update(MessageModel)
                        .where(
                            MessageModel.id.in_(to_read),
                            MessageModel.receipt_status != "read",
                        )
                        .values(receipt_status="read")
                        .returning(MessageModel.id)
                    )
                ).scalars().all()
                for msg_id in updated_read_ids:
                    results[msg_id] = (True, "read")

            if to_delivered:
                updated_deliv_ids = (
                    await self._session.execute(
                        update(MessageModel)
                        .where(
                            MessageModel.id.in_(to_delivered),
                            MessageModel.receipt_status == "sent",
                        )
                        .values(receipt_status="delivered")
                        .returning(MessageModel.id)
                    )
                ).scalars().all()
                for msg_id in updated_deliv_ids:
                    results[msg_id] = (True, "delivered")

        return results

    async def record_delivery_for_message(
        self,
        *,
        message_id: UUID,
        recipient_user_ids: Sequence[UUID],
        now_utc: datetime,
    ) -> list[ReceiptTransition]:
        if not recipient_user_ids:
            return []

        msg_row = (
            await self._session.execute(
                select(
                    MessageModel.id,
                    MessageModel.seq,
                    MessageModel.conversation_id,
                    MessageModel.sender_id,
                    MessageModel.created_at,
                    MessageModel.receipt_status,
                    MessageModel.kind,
                    MessageModel.deleted_at,
                    MessageModel.visible_only_to_user_id,
                    ConversationModel.type.label("conv_type"),
                )
                .join(ConversationModel, ConversationModel.id == MessageModel.conversation_id)
                .where(MessageModel.id == message_id)
                .with_for_update(of=MessageModel)
            )
        ).one_or_none()
        if (
            msg_row is None
            or msg_row.kind != "user_message"
            or msg_row.deleted_at is not None
            or msg_row.visible_only_to_user_id is not None
            or msg_row.conv_type not in ("dm", "group")
        ):
            return []

        eligible_recipients = [uid for uid in recipient_user_ids if uid != msg_row.sender_id]
        if not eligible_recipients:
            return []

        insert_stmt = (
            pg_insert(MessageReceiptModel)
            .values(
                [
                    {
                        "message_id": msg_row.id,
                        "recipient_user_id": uid,
                        "delivered_at": now_utc,
                    }
                    for uid in eligible_recipients
                ]
            )
            .on_conflict_do_nothing(
                index_elements=["message_id", "recipient_user_id"],
            )
        )
        await self._session.execute(insert_stmt)

        current_status = cast(ReceiptStatus, msg_row.receipt_status)
        if msg_row.conv_type == "group":
            changed, new_status = await self._recalculate_group_message_status(
                conversation_id=msg_row.conversation_id,
                message_id=msg_row.id,
                message_seq=msg_row.seq,
                message_created_at=msg_row.created_at,
                sender_id=msg_row.sender_id,
                current_status=current_status,
            )
            if not changed:
                return []
            return [
                ReceiptTransition(
                    conversation_id=msg_row.conversation_id,
                    sender_id=msg_row.sender_id,
                    message_id=msg_row.id,
                    seq=msg_row.seq,
                    receipt_status=new_status,
                )
            ]

        new_status = max_receipt_status(current_status, "delivered")
        if new_status == current_status:
            return []

        updated_id = (
            await self._session.execute(
                update(MessageModel)
                .where(
                    MessageModel.id == msg_row.id,
                    MessageModel.receipt_status == current_status,
                )
                .values(receipt_status=new_status)
                .returning(MessageModel.id)
            )
        ).scalar_one_or_none()
        if updated_id is None:
            return []
        return [
            ReceiptTransition(
                conversation_id=msg_row.conversation_id,
                sender_id=msg_row.sender_id,
                message_id=msg_row.id,
                seq=msg_row.seq,
                receipt_status=new_status,
            )
        ]

    async def record_delivery_catchup_for_user(
        self,
        *,
        user_id: UUID,
        now_utc: datetime,
    ) -> list[ReceiptTransition]:
        dm_not_blocked = ~exists(
            select(1).where(
                or_(
                    (UserBlockModel.blocker_user_id == user_id)
                    & (UserBlockModel.blocked_user_id == MessageModel.sender_id),
                    (UserBlockModel.blocker_user_id == MessageModel.sender_id)
                    & (UserBlockModel.blocked_user_id == user_id),
                )
            )
        )
        dm_rows = (
            await self._session.execute(
                select(
                    MessageModel.id,
                    MessageModel.seq,
                    MessageModel.conversation_id,
                    MessageModel.sender_id,
                    MessageModel.receipt_status,
                )
                .join(ConversationModel, ConversationModel.id == MessageModel.conversation_id)
                .join(
                    ConversationMemberModel,
                    (ConversationMemberModel.conversation_id == MessageModel.conversation_id)
                    & (ConversationMemberModel.user_id == user_id),
                )
                .outerjoin(
                    MessageReceiptModel,
                    (MessageReceiptModel.message_id == MessageModel.id)
                    & (MessageReceiptModel.recipient_user_id == user_id),
                )
                .where(
                    ConversationModel.type == "dm",
                    ConversationMemberModel.status == "active",
                    MessageModel.kind == "user_message",
                    MessageModel.deleted_at.is_(None),
                    MessageModel.visible_only_to_user_id.is_(None),
                    MessageModel.sender_id != user_id,
                    MessageModel.receipt_status != "read",
                    MessageReceiptModel.message_id.is_(None),
                    dm_not_blocked,
                )
                .order_by(MessageModel.seq.asc())
            )
        ).all()

        group_interval_exists = exists(
            select(1).where(
                GroupMembershipIntervalModel.conversation_id == MessageModel.conversation_id,
                GroupMembershipIntervalModel.user_id == user_id,
                GroupMembershipIntervalModel.is_discarded.is_(False),
                MessageModel.seq > GroupMembershipIntervalModel.start_seq,
                MessageModel.created_at >= GroupMembershipIntervalModel.start_at,
                or_(
                    GroupMembershipIntervalModel.end_seq.is_(None),
                    MessageModel.seq <= GroupMembershipIntervalModel.end_seq,
                ),
            )
        )
        group_rows = (
            await self._session.execute(
                select(
                    MessageModel.id,
                    MessageModel.seq,
                    MessageModel.conversation_id,
                    MessageModel.sender_id,
                    MessageModel.created_at,
                    MessageModel.receipt_status,
                )
                .join(ConversationModel, ConversationModel.id == MessageModel.conversation_id)
                .join(
                    ConversationMemberModel,
                    (ConversationMemberModel.conversation_id == MessageModel.conversation_id)
                    & (ConversationMemberModel.user_id == user_id),
                )
                .outerjoin(
                    MessageReceiptModel,
                    (MessageReceiptModel.message_id == MessageModel.id)
                    & (MessageReceiptModel.recipient_user_id == user_id),
                )
                .where(
                    ConversationModel.type == "group",
                    ConversationMemberModel.status == "active",
                    MessageModel.kind == "user_message",
                    MessageModel.deleted_at.is_(None),
                    MessageModel.visible_only_to_user_id.is_(None),
                    MessageModel.sender_id != user_id,
                    MessageReceiptModel.message_id.is_(None),
                    group_interval_exists,
                )
                .order_by(MessageModel.seq.asc())
            )
        ).all()

        all_insert_rows = [*dm_rows, *group_rows]
        if not all_insert_rows:
            return []

        for start in range(0, len(all_insert_rows), RECEIPT_BATCH_SIZE):
            chunk = all_insert_rows[start : start + RECEIPT_BATCH_SIZE]
            insert_stmt = (
                pg_insert(MessageReceiptModel)
                .values(
                    [
                        {
                            "message_id": row.id,
                            "recipient_user_id": user_id,
                            "delivered_at": now_utc,
                        }
                        for row in chunk
                    ]
                )
                .on_conflict_do_nothing(
                    index_elements=["message_id", "recipient_user_id"],
                )
            )
            await self._session.execute(insert_stmt)

        transitions: list[ReceiptTransition] = []
        to_advance_dm = [
            row
            for row in dm_rows
            if max_receipt_status(cast(ReceiptStatus, row.receipt_status), "delivered")
            != cast(ReceiptStatus, row.receipt_status)
        ]
        if to_advance_dm:
            advance_ids = [row.id for row in to_advance_dm]
            for start in range(0, len(advance_ids), RECEIPT_BATCH_SIZE):
                id_chunk = advance_ids[start : start + RECEIPT_BATCH_SIZE]
                updated_rows = (
                    await self._session.execute(
                        update(MessageModel)
                        .where(
                            MessageModel.id.in_(id_chunk),
                            MessageModel.receipt_status == "sent",
                        )
                        .values(receipt_status="delivered")
                        .returning(
                            MessageModel.conversation_id,
                            MessageModel.sender_id,
                            MessageModel.id,
                            MessageModel.seq,
                        )
                    )
                ).all()
                transitions.extend(
                    ReceiptTransition(
                        conversation_id=row.conversation_id,
                        sender_id=row.sender_id,
                        message_id=row.id,
                        seq=row.seq,
                        receipt_status="delivered",
                    )
                    for row in updated_rows
                )

        if group_rows:
            batch_statuses = await self._recalculate_group_messages_status_batch(
                [row.id for row in group_rows]
            )
            for row in group_rows:
                changed, new_status = batch_statuses.get(
                    row.id, (False, cast(ReceiptStatus, row.receipt_status))
                )
                if changed:
                    transitions.append(
                        ReceiptTransition(
                            conversation_id=row.conversation_id,
                            sender_id=row.sender_id,
                            message_id=row.id,
                            seq=row.seq,
                            receipt_status=new_status,
                        )
                    )
        return transitions

    async def record_read_for_conversation(
        self,
        *,
        conversation_id: UUID,
        reader_id: UUID,
        last_read_seq: int,
        now_utc: datetime,
    ) -> list[ReceiptTransition]:
        conv_row = (
            await self._session.execute(
                select(
                    ConversationModel.type,
                    ConversationModel.dm_user_low_id,
                    ConversationModel.dm_user_high_id,
                ).where(ConversationModel.id == conversation_id)
            )
        ).one_or_none()
        if conv_row is None or conv_row.type not in ("dm", "group"):
            return []
        conv_type = conv_row.type

        if (
            conv_type == "dm"
            and self._blocking_queries is not None
            and conv_row.dm_user_low_id is not None
            and conv_row.dm_user_high_id is not None
            and await self._blocking_queries.is_blocked_between(
                user_a_id=conv_row.dm_user_low_id, user_b_id=conv_row.dm_user_high_id
            )
        ):
            return []

        if conv_type == "group":
            member_status = (
                await self._session.execute(
                    select(ConversationMemberModel.status).where(
                        ConversationMemberModel.conversation_id == conversation_id,
                        ConversationMemberModel.user_id == reader_id,
                    )
                )
            ).scalar_one_or_none()
            if member_status != "active":
                return []

            group_interval_exists = exists(
                select(1).where(
                    GroupMembershipIntervalModel.conversation_id == MessageModel.conversation_id,
                    GroupMembershipIntervalModel.user_id == reader_id,
                    GroupMembershipIntervalModel.is_discarded.is_(False),
                    MessageModel.seq > GroupMembershipIntervalModel.start_seq,
                    MessageModel.created_at >= GroupMembershipIntervalModel.start_at,
                    or_(
                        GroupMembershipIntervalModel.end_seq.is_(None),
                        MessageModel.seq <= GroupMembershipIntervalModel.end_seq,
                    ),
                )
            )
            group_pending = (
                await self._session.execute(
                    select(
                        MessageModel.id,
                        MessageModel.seq,
                        MessageModel.conversation_id,
                        MessageModel.sender_id,
                        MessageModel.created_at,
                        MessageModel.receipt_status,
                        MessageReceiptModel.read_at.label("existing_read_at"),
                    )
                    .outerjoin(
                        MessageReceiptModel,
                        (MessageReceiptModel.message_id == MessageModel.id)
                        & (MessageReceiptModel.recipient_user_id == reader_id),
                    )
                    .where(
                        MessageModel.conversation_id == conversation_id,
                        MessageModel.kind == "user_message",
                        MessageModel.deleted_at.is_(None),
                        MessageModel.visible_only_to_user_id.is_(None),
                        MessageModel.sender_id != reader_id,
                        MessageModel.seq <= last_read_seq,
                        MessageReceiptModel.read_at.is_(None),
                        group_interval_exists,
                    )
                    .order_by(MessageModel.seq.asc())
                )
            ).all()
            if not group_pending:
                return []

            for start in range(0, len(group_pending), RECEIPT_BATCH_SIZE):
                chunk = group_pending[start : start + RECEIPT_BATCH_SIZE]
                insert_stmt = pg_insert(MessageReceiptModel).values(
                    [
                        {
                            "message_id": row.id,
                            "recipient_user_id": reader_id,
                            "delivered_at": now_utc,
                            "read_at": now_utc,
                        }
                        for row in chunk
                    ]
                )
                upsert_stmt = insert_stmt.on_conflict_do_update(
                    index_elements=["message_id", "recipient_user_id"],
                    set_={
                        "read_at": func.coalesce(
                            MessageReceiptModel.read_at,
                            func.greatest(
                                MessageReceiptModel.delivered_at,
                                insert_stmt.excluded.read_at,
                            ),
                        )
                    },
                )
                await self._session.execute(upsert_stmt)

            batch_statuses = await self._recalculate_group_messages_status_batch(
                [row.id for row in group_pending]
            )
            transitions: list[ReceiptTransition] = []
            for row in group_pending:
                _changed, new_status = batch_statuses.get(
                    row.id, (False, cast(ReceiptStatus, row.receipt_status))
                )
                # Always emit so open Message details drawers refresh live even when
                # aggregate receipt_status stays "delivered" or "sent".
                transitions.append(
                    ReceiptTransition(
                        conversation_id=row.conversation_id,
                        sender_id=row.sender_id,
                        message_id=row.id,
                        seq=row.seq,
                        receipt_status=new_status,
                    )
                )
            return transitions

        pending_rows = (
            await self._session.execute(
                select(
                    MessageModel.id,
                    MessageModel.seq,
                    MessageModel.conversation_id,
                    MessageModel.sender_id,
                    MessageModel.receipt_status,
                )
                .where(
                    MessageModel.conversation_id == conversation_id,
                    MessageModel.kind == "user_message",
                    MessageModel.deleted_at.is_(None),
                    MessageModel.visible_only_to_user_id.is_(None),
                    MessageModel.sender_id != reader_id,
                    MessageModel.seq <= last_read_seq,
                    MessageModel.receipt_status != "read",
                )
                .order_by(MessageModel.seq.asc())
            )
        ).all()
        if not pending_rows:
            return []

        for start in range(0, len(pending_rows), RECEIPT_BATCH_SIZE):
            chunk = pending_rows[start : start + RECEIPT_BATCH_SIZE]
            insert_stmt = pg_insert(MessageReceiptModel).values(
                [
                    {
                        "message_id": row.id,
                        "recipient_user_id": reader_id,
                        "delivered_at": now_utc,
                        "read_at": now_utc,
                    }
                    for row in chunk
                ]
            )
            upsert_stmt = insert_stmt.on_conflict_do_update(
                index_elements=["message_id", "recipient_user_id"],
                set_={
                    "read_at": func.coalesce(
                        MessageReceiptModel.read_at,
                        func.greatest(
                            MessageReceiptModel.delivered_at, insert_stmt.excluded.read_at
                        ),
                    )
                },
            )
            await self._session.execute(upsert_stmt)

        pending_ids = [row.id for row in pending_rows]
        transitions_dm: list[ReceiptTransition] = []
        for start in range(0, len(pending_ids), RECEIPT_BATCH_SIZE):
            id_chunk = pending_ids[start : start + RECEIPT_BATCH_SIZE]
            updated_rows = (
                await self._session.execute(
                    update(MessageModel)
                    .where(
                        MessageModel.id.in_(id_chunk),
                        MessageModel.receipt_status != "read",
                    )
                    .values(receipt_status="read")
                    .returning(
                        MessageModel.conversation_id,
                        MessageModel.sender_id,
                        MessageModel.id,
                        MessageModel.seq,
                    )
                )
            ).all()
            transitions_dm.extend(
                ReceiptTransition(
                    conversation_id=row.conversation_id,
                    sender_id=row.sender_id,
                    message_id=row.id,
                    seq=row.seq,
                    receipt_status="read",
                )
                for row in updated_rows
            )
        return transitions_dm

    async def recalculate_group_receipts_after_departure(
        self,
        *,
        conversation_id: UUID,
    ) -> list[ReceiptTransition]:
        pending_rows = (
            await self._session.execute(
                select(
                    MessageModel.id,
                    MessageModel.seq,
                    MessageModel.conversation_id,
                    MessageModel.sender_id,
                    MessageModel.created_at,
                    MessageModel.receipt_status,
                )
                .where(
                    MessageModel.conversation_id == conversation_id,
                    MessageModel.kind == "user_message",
                    MessageModel.deleted_at.is_(None),
                    MessageModel.visible_only_to_user_id.is_(None),
                    MessageModel.receipt_status != "read",
                )
                .order_by(MessageModel.seq.asc())
            )
        ).all()
        if not pending_rows:
            return []

        batch_statuses = await self._recalculate_group_messages_status_batch(
            [row.id for row in pending_rows]
        )
        transitions: list[ReceiptTransition] = []
        for row in pending_rows:
            changed, new_status = batch_statuses.get(
                row.id, (False, cast(ReceiptStatus, row.receipt_status))
            )
            if changed:
                transitions.append(
                    ReceiptTransition(
                        conversation_id=row.conversation_id,
                        sender_id=row.sender_id,
                        message_id=row.id,
                        seq=row.seq,
                        receipt_status=new_status,
                    )
                )
        return transitions

    async def get_group_message_details(
        self,
        *,
        conversation_id: UUID,
        message_id: UUID,
        viewer_id: UUID,
        visibility: ParticipantVisibility | None = None,
    ) -> MessageDetailsResult:
        conv_type = (
            await self._session.execute(
                select(ConversationModel.type).where(ConversationModel.id == conversation_id)
            )
        ).scalar_one_or_none()
        if conv_type != "group":
            raise ConversationUnavailableError()

        msg_row = (
            await self._session.execute(
                select(
                    MessageModel.id,
                    MessageModel.seq,
                    MessageModel.conversation_id,
                    MessageModel.sender_id,
                    MessageModel.created_at,
                    MessageModel.kind,
                    MessageModel.deleted_at,
                    MessageModel.receipt_status,
                    MessageModel.visible_only_to_user_id,
                ).where(
                    MessageModel.id == message_id,
                    MessageModel.conversation_id == conversation_id,
                )
            )
        ).one_or_none()
        if msg_row is None or msg_row.kind != "user_message":
            raise MessageNotFoundError()
        if visibility is not None and not is_message_row_visible_to_viewer(
            viewer_id=viewer_id,
            message_seq=msg_row.seq,
            message_created_at=msg_row.created_at,
            visible_only_to_user_id=msg_row.visible_only_to_user_id,
            cleared_at=visibility.cleared_at,
            cleared_before_seq=visibility.cleared_before_seq,
            joined_at=visibility.joined_at,
            joined_after_seq=visibility.joined_after_seq,
            visibility_intervals=visibility.visibility_intervals,
        ):
            raise MessageNotFoundError()
        if msg_row.sender_id != viewer_id:
            raise MessageDetailsForbiddenError()
        if msg_row.deleted_at is not None:
            raise MessageAlreadyDeletedError()

        eligible_exists = exists(
            select(1).where(
                GroupMembershipIntervalModel.conversation_id
                == ConversationMemberModel.conversation_id,
                GroupMembershipIntervalModel.user_id == ConversationMemberModel.user_id,
                GroupMembershipIntervalModel.is_discarded.is_(False),
                msg_row.seq > GroupMembershipIntervalModel.start_seq,
                msg_row.created_at >= GroupMembershipIntervalModel.start_at,
                or_(
                    GroupMembershipIntervalModel.end_seq.is_(None),
                    msg_row.seq <= GroupMembershipIntervalModel.end_seq,
                ),
            )
        )
        member_rows = (
            await self._session.execute(
                select(
                    UserModel.id.label("user_id"),
                    UserModel.display_name,
                    UserModel.username,
                    MessageReceiptModel.read_at,
                )
                .select_from(ConversationMemberModel)
                .join(UserModel, UserModel.id == ConversationMemberModel.user_id)
                .outerjoin(
                    MessageReceiptModel,
                    (MessageReceiptModel.message_id == msg_row.id)
                    & (MessageReceiptModel.recipient_user_id == ConversationMemberModel.user_id),
                )
                .where(
                    ConversationMemberModel.conversation_id == conversation_id,
                    ConversationMemberModel.status == "active",
                    ConversationMemberModel.user_id != msg_row.sender_id,
                    eligible_exists,
                )
            )
        ).all()

        read_by: list[MessageReaderEntry] = []
        unread_by: list[MessageUnreadMemberEntry] = []
        for row in member_rows:
            if row.read_at is not None:
                read_by.append(
                    MessageReaderEntry(
                        user_id=row.user_id,
                        display_name=row.display_name,
                        username=row.username,
                        read_at=row.read_at,
                    )
                )
            else:
                unread_by.append(
                    MessageUnreadMemberEntry(
                        user_id=row.user_id,
                        display_name=row.display_name,
                        username=row.username,
                    )
                )

        # Deterministic ordering (A-004):
        # read_by: (read_at DESC, lower(display_name) ASC, user_id ASC)
        read_by.sort(key=lambda e: (-e.read_at.timestamp(), e.display_name.lower(), str(e.user_id)))
        # unread_by: (lower(display_name) ASC, user_id ASC)
        unread_by.sort(key=lambda e: (e.display_name.lower(), str(e.user_id)))

        return MessageDetailsResult(
            message_id=msg_row.id,
            conversation_id=msg_row.conversation_id,
            receipt_status=cast(ReceiptStatus, msg_row.receipt_status),
            read_by=read_by,
            unread_by=unread_by,
        )
