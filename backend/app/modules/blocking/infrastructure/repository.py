from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounts.infrastructure.models import UserModel
from app.modules.blocking.domain.entities import (
    BlockActionResult,
    BlockedUserEntry,
    BlockPairState,
    UnblockActionResult,
)
from app.modules.blocking.infrastructure.models import UserBlockModel

MAX_BLOCKED_USERS_LIMIT = 500


class BlockingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def block_user(
        self,
        *,
        blocker_id: UUID,
        blocked_id: UUID,
        now_utc: datetime,
    ) -> BlockActionResult | None:
        """Idempotently create a directional block record and return live user metadata.

        Returns None if blocked_id does not correspond to an existing user.
        """
        target_row = (
            await self._session.execute(
                select(
                    UserModel.id,
                    UserModel.display_name,
                    UserModel.username,
                ).where(UserModel.id == blocked_id)
            )
        ).one_or_none()
        if target_row is None:
            return None

        for _attempt in range(3):
            insert_stmt = (
                pg_insert(UserBlockModel)
                .values(
                    blocker_user_id=blocker_id,
                    blocked_user_id=blocked_id,
                    created_at=now_utc,
                )
                .on_conflict_do_nothing(
                    index_elements=["blocker_user_id", "blocked_user_id"],
                )
                .returning(UserBlockModel.created_at)
            )
            inserted_at = (await self._session.execute(insert_stmt)).scalar_one_or_none()
            if inserted_at is not None:
                return BlockActionResult(
                    blocked_user=BlockedUserEntry(
                        id=target_row.id,
                        display_name=target_row.display_name,
                        username=target_row.username,
                        blocked_at=inserted_at,
                    ),
                    changed=True,
                )

            existing_at = (
                await self._session.execute(
                    select(UserBlockModel.created_at).where(
                        UserBlockModel.blocker_user_id == blocker_id,
                        UserBlockModel.blocked_user_id == blocked_id,
                    )
                )
            ).scalar_one_or_none()
            if existing_at is not None:
                return BlockActionResult(
                    blocked_user=BlockedUserEntry(
                        id=target_row.id,
                        display_name=target_row.display_name,
                        username=target_row.username,
                        blocked_at=existing_at,
                    ),
                    changed=False,
                )

        # Fallback if concurrent DELETE wins 3 consecutive races: report the current row or insert.
        return BlockActionResult(
            blocked_user=BlockedUserEntry(
                id=target_row.id,
                display_name=target_row.display_name,
                username=target_row.username,
                blocked_at=now_utc,
            ),
            changed=False,
        )

    async def unblock_user(
        self,
        *,
        blocker_id: UUID,
        blocked_id: UUID,
    ) -> UnblockActionResult:
        """Idempotently remove a directional block record without mutating messages."""
        stmt = (
            delete(UserBlockModel)
            .where(
                UserBlockModel.blocker_user_id == blocker_id,
                UserBlockModel.blocked_user_id == blocked_id,
            )
            .returning(UserBlockModel.blocked_user_id)
        )
        deleted_id = (await self._session.execute(stmt)).scalar_one_or_none()
        return UnblockActionResult(
            unblocked_user_id=blocked_id,
            changed=deleted_id is not None,
        )

    async def list_blocked_users(
        self,
        *,
        blocker_id: UUID,
        limit: int = MAX_BLOCKED_USERS_LIMIT,
    ) -> list[BlockedUserEntry]:
        """Return currently blocked users with live display_name and immutable username."""
        effective_limit = min(max(1, limit), MAX_BLOCKED_USERS_LIMIT)
        stmt = (
            select(
                UserModel.id,
                UserModel.display_name,
                UserModel.username,
                UserBlockModel.created_at,
            )
            .join(UserModel, UserModel.id == UserBlockModel.blocked_user_id)
            .where(UserBlockModel.blocker_user_id == blocker_id)
            .order_by(
                UserBlockModel.created_at.desc(),
                UserBlockModel.blocked_user_id.asc(),
            )
            .limit(effective_limit)
        )
        rows = (await self._session.execute(stmt)).all()
        return [
            BlockedUserEntry(
                id=row.id,
                display_name=row.display_name,
                username=row.username,
                blocked_at=row.created_at,
            )
            for row in rows
        ]

    async def is_blocked(self, *, blocker_id: UUID, blocked_id: UUID) -> bool:
        stmt = select(UserBlockModel.blocker_user_id).where(
            UserBlockModel.blocker_user_id == blocker_id,
            UserBlockModel.blocked_user_id == blocked_id,
        )
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None

    async def is_blocked_between(self, *, user_a_id: UUID, user_b_id: UUID) -> bool:
        stmt = (
            select(UserBlockModel.blocker_user_id)
            .where(
                or_(
                    and_(
                        UserBlockModel.blocker_user_id == user_a_id,
                        UserBlockModel.blocked_user_id == user_b_id,
                    ),
                    and_(
                        UserBlockModel.blocker_user_id == user_b_id,
                        UserBlockModel.blocked_user_id == user_a_id,
                    ),
                )
            )
            .limit(1)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None

    async def get_block_state_between(
        self,
        *,
        viewer_id: UUID,
        partner_id: UUID,
    ) -> BlockPairState:
        stmt = select(
            UserBlockModel.blocker_user_id,
            UserBlockModel.blocked_user_id,
        ).where(
            or_(
                and_(
                    UserBlockModel.blocker_user_id == viewer_id,
                    UserBlockModel.blocked_user_id == partner_id,
                ),
                and_(
                    UserBlockModel.blocker_user_id == partner_id,
                    UserBlockModel.blocked_user_id == viewer_id,
                ),
            )
        )
        rows = (await self._session.execute(stmt)).all()
        viewer_blocks_partner = False
        partner_blocks_viewer = False
        for row in rows:
            if row.blocker_user_id == viewer_id and row.blocked_user_id == partner_id:
                viewer_blocks_partner = True
            elif row.blocker_user_id == partner_id and row.blocked_user_id == viewer_id:
                partner_blocks_viewer = True
        return BlockPairState(
            viewer_blocks_partner=viewer_blocks_partner,
            partner_blocks_viewer=partner_blocks_viewer,
        )

    async def get_blocked_partner_ids(
        self,
        *,
        blocker_id: UUID,
        candidate_ids: set[UUID],
    ) -> set[UUID]:
        if not candidate_ids:
            return set()
        stmt = select(UserBlockModel.blocked_user_id).where(
            UserBlockModel.blocker_user_id == blocker_id,
            UserBlockModel.blocked_user_id.in_(candidate_ids),
        )
        return set((await self._session.execute(stmt)).scalars().all())
