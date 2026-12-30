from __future__ import annotations

import logging
from collections import defaultdict
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.blocking.infrastructure.repository import BlockingRepository
from app.modules.messaging.domain.entities import ReceiptTransition
from app.modules.messaging.infrastructure.repository import MessagingRepository
from app.modules.realtime.domain.events import (
    MessageReceiptUpdatedPayload,
    MessageReceiptUpdateItemPayload,
    build_event_envelope,
)
from app.modules.realtime.domain.ports import RealtimeBroker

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
    ) -> None:
        self._session_factory = session_factory
        self._realtime_broker = realtime_broker

    async def on_user_connected(self, *, user_id: UUID, became_online: bool) -> None:
        _ = became_online
        now_utc = datetime.now(UTC)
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

    async def on_user_disconnected(self, *, user_id: UUID) -> None:
        _ = user_id

    async def on_typing_signal(
        self,
        *,
        user_id: UUID,
        conversation_id: UUID,
        is_typing: bool,
    ) -> None:
        _ = (user_id, conversation_id, is_typing)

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
        _ = departed_user_id
        try:
            async with self._session_factory() as session:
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

        if transitions:
            await publish_receipt_transitions(
                realtime_broker=self._realtime_broker,
                transitions=transitions,
            )
