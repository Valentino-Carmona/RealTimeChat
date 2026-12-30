from __future__ import annotations

import logging
from collections import defaultdict
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.accounts.infrastructure.repository import AccountsRepository
from app.modules.blocking.infrastructure.repository import BlockingRepository
from app.modules.conversations.infrastructure.repository import ConversationsRepository
from app.modules.messaging.domain.entities import ReceiptTransition
from app.modules.messaging.infrastructure.repository import MessagingRepository
from app.modules.realtime.domain.events import (
    MessageReceiptUpdatedPayload,
    MessageReceiptUpdateItemPayload,
    PartnerPresencePayload,
    PresenceUpdatedPayload,
    TypingUpdatedPayload,
    TypingUserPayload,
    build_event_envelope,
)
from app.modules.realtime.domain.ports import RealtimeBroker
from app.modules.realtime.infrastructure.typing_tracker import (
    ActiveTyper,
    InMemoryTypingTracker,
)

logger = logging.getLogger(__name__)


async def publish_receipt_transitions(
    *,
    realtime_broker: RealtimeBroker,
    transitions: list[ReceiptTransition],
) -> None:
    if not transitions:
        return
    grouped: dict[tuple[UUID, UUID], list[MessageReceiptUpdateItemPayload]] = defaultdict(list)
    for item in transitions:
        grouped[(item.sender_id, item.conversation_id)].append(
            MessageReceiptUpdateItemPayload(
                message_id=item.message_id,
                seq=item.seq,
                receipt_status=item.receipt_status,
            )
        )
    for (sender_id, conversation_id), updates in grouped.items():
        updates.sort(key=lambda u: u.seq)
        event = build_event_envelope(
            "message_receipt_updated",
            MessageReceiptUpdatedPayload(
                conversation_id=conversation_id,
                updates=updates,
            ),
        )
        try:
            await realtime_broker.publish_to_user(sender_id, event.to_dict())
        except Exception:
            logger.warning(
                "Post-commit realtime publish failed for message_receipt_updated",
                extra={
                    "event": "realtime_publish_failed",
                    "event_type": "message_receipt_updated",
                    "conversation_id": str(conversation_id),
                    "sender_id": str(sender_id),
                },
            )


class RealtimeLifecycleService:
    """Concrete implementation of RealtimeLifecycleHandler and ConversationReceiptHook.

    Lives in `messaging` to keep the module dependency graph strictly acyclic:
    messaging -> conversations -> blocking -> realtime -> accounts.
    """

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        realtime_broker: RealtimeBroker,
        typing_tracker: InMemoryTypingTracker | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._realtime_broker = realtime_broker
        self._typing_tracker = typing_tracker

    async def _publish_typing(
        self,
        *,
        conversation_id: UUID,
        typers: tuple[ActiveTyper, ...],
        recipient_ids: list[UUID],
        exclude_user_id: UUID | None = None,
    ) -> None:
        if not recipient_ids:
            return
        event = build_event_envelope(
            "typing_updated",
            TypingUpdatedPayload(
                conversation_id=conversation_id,
                typers=[
                    TypingUserPayload(user_id=t.user_id, display_name=t.display_name)
                    for t in typers
                ],
            ),
        )
        payload = event.to_dict()
        for recipient_id in recipient_ids:
            if exclude_user_id is not None and recipient_id == exclude_user_id:
                continue
            try:
                await self._realtime_broker.publish_to_user(recipient_id, payload)
            except Exception:
                logger.warning(
                    "Post-commit realtime publish failed for typing_updated",
                    extra={
                        "event": "realtime_publish_failed",
                        "event_type": "typing_updated",
                        "conversation_id": str(conversation_id),
                        "recipient_id": str(recipient_id),
                    },
                )

    async def on_typing_expiry(
        self,
        conversation_id: UUID,
        remaining: tuple[ActiveTyper, ...],
    ) -> None:
        try:
            async with self._session_factory() as session:
                conv_repo = ConversationsRepository(session)
                recipient_ids = await conv_repo.get_active_member_ids_for_conversation(
                    conversation_id=conversation_id
                )
        except Exception:
            logger.warning(
                "Failed to resolve recipients for typing expiry",
                extra={
                    "event": "typing_expiry_recipients_failed",
                    "conversation_id": str(conversation_id),
                },
            )
            return
        await self._publish_typing(
            conversation_id=conversation_id,
            typers=remaining,
            recipient_ids=recipient_ids,
        )

    async def _publish_presence(
        self,
        *,
        recipient_ids: list[UUID],
        subject_user_id: UUID,
        presence: PartnerPresencePayload | None,
    ) -> None:
        if not recipient_ids:
            return
        event = build_event_envelope(
            "presence_updated",
            PresenceUpdatedPayload(user_id=subject_user_id, presence=presence),
        )
        payload = event.to_dict()
        for recipient_id in recipient_ids:
            try:
                await self._realtime_broker.publish_to_user(recipient_id, payload)
            except Exception:
                logger.warning(
                    "Post-commit realtime publish failed for presence_updated",
                    extra={
                        "event": "realtime_publish_failed",
                        "event_type": "presence_updated",
                        "user_id": str(subject_user_id),
                        "recipient_id": str(recipient_id),
                    },
                )

    async def on_user_connected(self, *, user_id: UUID, became_online: bool) -> None:
        now_utc = datetime.now(UTC)
        partner_ids: list[UUID] = []
        try:
            async with self._session_factory() as session:
                repo = MessagingRepository(
                    session,
                    blocking_queries=BlockingRepository(session),
                )
                transitions = await repo.record_delivery_catchup_for_user(
                    user_id=user_id,
                    now_utc=now_utc,
                )
                # Commit per-recipient delivered_at rows even when the aggregate
                # group status stays "sent" while other eligible members are offline.
                await session.commit()
                if became_online:
                    conv_repo = ConversationsRepository(session)
                    partner_ids = await conv_repo.list_unblocked_dm_partner_ids(user_id=user_id)
        except Exception:
            logger.warning(
                "Delivery catch-up failed on WebSocket connect",
                extra={"event": "ws_delivery_catchup_failed", "user_id": str(user_id)},
            )
            return

        if transitions:
            await publish_receipt_transitions(
                realtime_broker=self._realtime_broker,
                transitions=transitions,
            )
        if became_online and partner_ids:
            await self._publish_presence(
                recipient_ids=partner_ids,
                subject_user_id=user_id,
                presence=PartnerPresencePayload(is_online=True, last_seen_at=None),
            )

    async def on_user_disconnected(self, *, user_id: UUID) -> None:
        cleared_conversations: dict[UUID, tuple[ActiveTyper, ...]] = {}
        if self._typing_tracker is not None:
            cleared_conversations = self._typing_tracker.clear_user(user_id)

        now_utc = datetime.now(UTC)
        last_seen_at: datetime | None = None
        partner_ids: list[UUID] = []
        typing_recipients: dict[UUID, list[UUID]] = {}
        try:
            async with self._session_factory() as session:
                accounts_repo = AccountsRepository(session)
                last_seen_at = await accounts_repo.update_last_seen(
                    user_id=user_id,
                    now_utc=now_utc,
                )
                conv_repo = ConversationsRepository(session)
                partner_ids = await conv_repo.list_unblocked_dm_partner_ids(user_id=user_id)
                for conv_id in cleared_conversations:
                    typing_recipients[
                        conv_id
                    ] = await conv_repo.get_active_member_ids_for_conversation(
                        conversation_id=conv_id
                    )
                await session.commit()
        except Exception:
            logger.warning(
                "Failed to persist last_seen_at on user disconnect",
                extra={"event": "ws_disconnect_presence_failed", "user_id": str(user_id)},
            )
            return

        for conv_id, remaining in cleared_conversations.items():
            await self._publish_typing(
                conversation_id=conv_id,
                typers=remaining,
                recipient_ids=typing_recipients.get(conv_id, []),
                exclude_user_id=user_id,
            )

        if partner_ids and not self._realtime_broker.is_user_online(user_id):
            await self._publish_presence(
                recipient_ids=partner_ids,
                subject_user_id=user_id,
                presence=PartnerPresencePayload(
                    is_online=False,
                    last_seen_at=last_seen_at if last_seen_at is not None else now_utc,
                ),
            )

    async def on_block_state_changed(
        self,
        *,
        user_a_id: UUID,
        user_b_id: UUID,
        is_blocked: bool,
    ) -> None:
        try:
            async with self._session_factory() as session:
                conv_repo = ConversationsRepository(session)
                dm_id = await conv_repo.get_dm_conversation_id_between(
                    user_a_id=user_a_id,
                    user_b_id=user_b_id,
                )
        except Exception:
            logger.warning(
                "Failed to resolve DM conversation on block state change",
                extra={"event": "block_presence_dm_lookup_failed"},
            )
            return

        if dm_id is None:
            return

        if is_blocked:
            if self._typing_tracker is not None:
                changed, _ = self._typing_tracker.clear_conversation(dm_id)
                if changed:
                    await self._publish_typing(
                        conversation_id=dm_id,
                        typers=(),
                        recipient_ids=[user_a_id, user_b_id],
                    )
            await self._publish_presence(
                recipient_ids=[user_a_id],
                subject_user_id=user_b_id,
                presence=None,
            )
            await self._publish_presence(
                recipient_ids=[user_b_id],
                subject_user_id=user_a_id,
                presence=None,
            )
            return

        try:
            async with self._session_factory() as session:
                blocking_repo = BlockingRepository(session)
                still_blocked = await blocking_repo.is_blocked_between(
                    user_a_id=user_a_id,
                    user_b_id=user_b_id,
                )
                if still_blocked:
                    return
                accounts_repo = AccountsRepository(session)
                last_seen_map = await accounts_repo.get_last_seen_map({user_a_id, user_b_id})
        except Exception:
            logger.warning(
                "Failed to resolve presence after unblock",
                extra={"event": "unblock_presence_failed"},
            )
            return

        a_online = self._realtime_broker.is_user_online(user_a_id)
        b_online = self._realtime_broker.is_user_online(user_b_id)
        await self._publish_presence(
            recipient_ids=[user_a_id],
            subject_user_id=user_b_id,
            presence=PartnerPresencePayload(
                is_online=b_online,
                last_seen_at=None if b_online else last_seen_map.get(user_b_id),
            ),
        )
        await self._publish_presence(
            recipient_ids=[user_b_id],
            subject_user_id=user_a_id,
            presence=PartnerPresencePayload(
                is_online=a_online,
                last_seen_at=None if a_online else last_seen_map.get(user_a_id),
            ),
        )

    async def on_typing_signal(
        self,
        *,
        user_id: UUID,
        conversation_id: UUID,
        is_typing: bool,
    ) -> None:
        if self._typing_tracker is None:
            return
        if not is_typing:
            changed, remaining = self._typing_tracker.stop_typing(
                conversation_id=conversation_id,
                user_id=user_id,
            )
            if not changed:
                return
            try:
                async with self._session_factory() as session:
                    conv_repo = ConversationsRepository(session)
                    recipient_ids = await conv_repo.get_active_member_ids_for_conversation(
                        conversation_id=conversation_id
                    )
            except Exception:
                logger.warning(
                    "Failed to resolve recipients for typing stop",
                    extra={
                        "event": "typing_stop_recipients_failed",
                        "conversation_id": str(conversation_id),
                    },
                )
                return
            await self._publish_typing(
                conversation_id=conversation_id,
                typers=remaining,
                recipient_ids=recipient_ids,
                exclude_user_id=user_id,
            )
            return

        try:
            async with self._session_factory() as session:
                conv_repo = ConversationsRepository(session)
                context = await conv_repo.get_typing_dispatch_context(
                    conversation_id=conversation_id,
                    user_id=user_id,
                )
        except Exception:
            logger.warning(
                "Failed to resolve typing context",
                extra={
                    "event": "typing_context_failed",
                    "conversation_id": str(conversation_id),
                },
            )
            return
        if context is None:
            return
        display_name, recipient_ids = context
        changed, typers = self._typing_tracker.start_typing(
            conversation_id=conversation_id,
            user_id=user_id,
            display_name=display_name,
        )
        if not changed:
            return
        await self._publish_typing(
            conversation_id=conversation_id,
            typers=typers,
            recipient_ids=recipient_ids,
            exclude_user_id=user_id,
        )

    async def on_conversation_read(
        self,
        *,
        conversation_id: UUID,
        reader_id: UUID,
        last_read_seq: int,
    ) -> None:
        now_utc = datetime.now(UTC)
        async with self._session_factory() as session:
            repo = MessagingRepository(
                session,
                blocking_queries=BlockingRepository(session),
            )
            transitions = await repo.record_read_for_conversation(
                conversation_id=conversation_id,
                reader_id=reader_id,
                last_read_seq=last_read_seq,
                now_utc=now_utc,
            )
            if transitions:
                await session.commit()

        if transitions:
            await publish_receipt_transitions(
                realtime_broker=self._realtime_broker,
                transitions=transitions,
            )

    async def on_member_departed(
        self,
        *,
        conversation_id: UUID,
        departed_user_id: UUID,
    ) -> None:
        typing_changed = False
        remaining_typers: tuple[ActiveTyper, ...] = ()
        if self._typing_tracker is not None:
            typing_changed, remaining_typers = self._typing_tracker.stop_typing(
                conversation_id=conversation_id,
                user_id=departed_user_id,
            )
        recipient_ids: list[UUID] = []
        try:
            async with self._session_factory() as session:
                if typing_changed:
                    conv_repo = ConversationsRepository(session)
                    recipient_ids = await conv_repo.get_active_member_ids_for_conversation(
                        conversation_id=conversation_id
                    )
                repo = MessagingRepository(
                    session,
                    blocking_queries=BlockingRepository(session),
                )
                transitions = await repo.recalculate_group_receipts_after_departure(
                    conversation_id=conversation_id,
                )
                if transitions:
                    await session.commit()
        except Exception:
            logger.warning(
                "Group receipt recalculation failed after member departure",
                extra={
                    "event": "group_receipt_recalc_failed",
                    "conversation_id": str(conversation_id),
                },
            )
            return

        if typing_changed and recipient_ids:
            await self._publish_typing(
                conversation_id=conversation_id,
                typers=remaining_typers,
                recipient_ids=recipient_ids,
                exclude_user_id=departed_user_id,
            )

        if transitions:
            await publish_receipt_transitions(
                realtime_broker=self._realtime_broker,
                transitions=transitions,
            )
