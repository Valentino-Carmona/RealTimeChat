from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.modules.blocking.domain.entities import (
    BlockActionResult,
    BlockedUserEntry,
    UnblockActionResult,
)


class BlockedUserEntryResponse(BaseModel):
    id: UUID
    display_name: str
    username: str
    blocked_at: datetime

    @classmethod
    def from_entity(cls, entity: BlockedUserEntry) -> BlockedUserEntryResponse:
        return cls(
            id=entity.id,
            display_name=entity.display_name,
            username=entity.username,
            blocked_at=entity.blocked_at,
        )


class BlockedUsersListResponse(BaseModel):
    items: list[BlockedUserEntryResponse]

    @classmethod
    def from_entries(cls, entries: list[BlockedUserEntry]) -> BlockedUsersListResponse:
        return cls(
            items=[BlockedUserEntryResponse.from_entity(entry) for entry in entries],
        )


class BlockUserResponse(BaseModel):
    blocked_user: BlockedUserEntryResponse

    @classmethod
    def from_result(cls, result: BlockActionResult) -> BlockUserResponse:
        return cls(
            blocked_user=BlockedUserEntryResponse.from_entity(result.blocked_user),
        )


class UnblockUserResponse(BaseModel):
    unblocked_user_id: UUID

    @classmethod
    def from_result(cls, result: UnblockActionResult) -> UnblockUserResponse:
        return cls(unblocked_user_id=result.unblocked_user_id)
