from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class BlockedUserEntry:
    id: UUID
    display_name: str
    username: str
    blocked_at: datetime


@dataclass(frozen=True, slots=True)
class BlockActionResult:
    blocked_user: BlockedUserEntry
    changed: bool


@dataclass(frozen=True, slots=True)
class UnblockActionResult:
    unblocked_user_id: UUID
    changed: bool


@dataclass(frozen=True, slots=True)
class BlockPairState:
    viewer_blocks_partner: bool
    partner_blocks_viewer: bool

    @property
    def is_blocked_between(self) -> bool:
        """True iff either user currently blocks the other (INV-7)."""
        return self.viewer_blocks_partner or self.partner_blocks_viewer
