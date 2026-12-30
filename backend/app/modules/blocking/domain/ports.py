from __future__ import annotations

from typing import Protocol
from uuid import UUID

from app.modules.blocking.domain.entities import BlockPairState


class BlockingQueryPort(Protocol):
    async def is_blocked(self, *, blocker_id: UUID, blocked_id: UUID) -> bool:
        """Return True iff blocker_id currently blocks blocked_id (directional)."""
        ...

    async def is_blocked_between(self, *, user_a_id: UUID, user_b_id: UUID) -> bool:
        """Return True iff blocks(A, B) OR blocks(B, A) (bidirectional, INV-7)."""
        ...

    async def get_block_state_between(
        self,
        *,
        viewer_id: UUID,
        partner_id: UUID,
    ) -> BlockPairState:
        """Return both directional flags for server-side decision making.

        Callers MUST NEVER expose partner_blocks_viewer to clients (INV-2).
        """
        ...

    async def get_blocked_partner_ids(
        self,
        *,
        blocker_id: UUID,
        candidate_ids: set[UUID],
    ) -> set[UUID]:
        """Batch lookup of candidate_ids blocked by blocker_id (avoids N+1 queries)."""
        ...

    async def has_any_blocker_among(
        self,
        *,
        blocked_id: UUID,
        candidate_blocker_ids: set[UUID],
    ) -> bool:
        """Return True iff any user in candidate_blocker_ids currently blocks blocked_id."""
        ...


class BlockPresenceNotifier(Protocol):
    async def on_block_state_changed(
        self,
        *,
        user_a_id: UUID,
        user_b_id: UUID,
        is_blocked: bool,
    ) -> None:
        """Update live DM presence and typing visibility after a block or unblock commits."""
        ...
