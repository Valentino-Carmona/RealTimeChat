from __future__ import annotations

from typing import Protocol
from uuid import UUID


class ConversationReceiptHook(Protocol):
    async def on_conversation_read(
        self,
        *,
        conversation_id: UUID,
        reader_id: UUID,
        last_read_seq: int,
    ) -> None:
        """Record read receipts and notify affected senders after the read cursor advances."""
        ...

    async def on_member_departed(
        self,
        *,
        conversation_id: UUID,
        departed_user_id: UUID,
    ) -> None:
        """Clear typing state and recalculate group receipts after departure or removal."""
        ...
