from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.blocking.infrastructure.repository import BlockingRepository


async def _create_user(db: AsyncSession, suffix: str) -> UUID:
    user_id = uuid4()
    await db.execute(
        text(
            """
            INSERT INTO users (id, email, email_normalized, username, username_normalized,
                               display_name, password_hash)
            VALUES (:id, :email, :email_norm, :username, :username_norm, :display_name, 'hash')
            """
        ),
        {
            "id": str(user_id),
            "email": f"{suffix}@example.com",
            "email_norm": f"{suffix}@example.com",
            "username": suffix,
            "username_norm": suffix.lower(),
            "display_name": f"User {suffix}",
        },
    )
    await db.flush()
    return user_id


@pytest.mark.asyncio
async def test_has_any_blocker_among(db_session: AsyncSession) -> None:
    alice = await _create_user(db_session, "blk_alice")
    bob = await _create_user(db_session, "blk_bob")
    carol = await _create_user(db_session, "blk_carol")
    dave = await _create_user(db_session, "blk_dave")

    # Alice blocks Bob; Bob blocks Dave (reverse direction wrt Alice)
    await db_session.execute(
        text(
            """
            INSERT INTO user_blocks (blocker_user_id, blocked_user_id)
            VALUES (:blocker, :blocked)
            """
        ),
        {"blocker": str(alice), "blocked": str(bob)},
    )
    await db_session.execute(
        text(
            """
            INSERT INTO user_blocks (blocker_user_id, blocked_user_id)
            VALUES (:blocker, :blocked)
            """
        ),
        {"blocker": str(bob), "blocked": str(dave)},
    )
    await db_session.commit()

    repo = BlockingRepository(db_session)

    # Empty set -> False
    assert await repo.has_any_blocker_among(blocked_id=bob, candidate_blocker_ids=set()) is False

    # No blocker -> False
    assert await repo.has_any_blocker_among(blocked_id=bob, candidate_blocker_ids={carol}) is False

    # Single blocker -> True
    assert await repo.has_any_blocker_among(blocked_id=bob, candidate_blocker_ids={alice}) is True

    # Mixed blocked + unblocked -> True
    assert (
        await repo.has_any_blocker_among(blocked_id=bob, candidate_blocker_ids={carol, alice})
        is True
    )

    # Reverse direction ignored (Bob blocked Dave, not Dave blocked Bob)
    assert await repo.has_any_blocker_among(blocked_id=bob, candidate_blocker_ids={dave}) is False
