from __future__ import annotations

import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.database import build_async_engine

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent


def _run_alembic(db_url: str, *args: str) -> None:
    env = os.environ.copy()
    env["DATABASE_URL"] = db_url
    env["DATABASE_MIGRATION_URL"] = db_url
    subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env=env,
        check=True,
    )


async def test_migration_0008_schema_indexes_constraints_and_round_trip(
    migrated_database_url: str,
) -> None:
    _run_alembic(migrated_database_url, "downgrade", "0008_blocking_and_privacy")
    engine: AsyncEngine = build_async_engine(migrated_database_url)
    try:
        async with engine.begin() as conn:
            # Verify revision under test is 0008_blocking_and_privacy
            rev_res = await conn.execute(text("SELECT version_num FROM alembic_version"))
            assert rev_res.scalar_one() == "0008_blocking_and_privacy"

            # Verify user_blocks columns and types
            ub_cols_res = await conn.execute(
                text(
                    """
                    SELECT column_name, data_type, is_nullable
                    FROM information_schema.columns
                    WHERE table_name = 'user_blocks'
                    ORDER BY column_name
                    """
                )
            )
            ub_cols = {row[0]: (row[1], row[2]) for row in ub_cols_res.fetchall()}
            assert ub_cols == {
                "blocked_user_id": ("uuid", "NO"),
                "blocker_user_id": ("uuid", "NO"),
                "created_at": ("timestamp with time zone", "NO"),
            }

            # Verify composite PK (blocker_user_id, blocked_user_id)
            pk_res = await conn.execute(
                text(
                    """
                    SELECT kcu.column_name
                    FROM information_schema.table_constraints tc
                    JOIN information_schema.key_column_usage kcu
                      ON tc.constraint_name = kcu.constraint_name
                     AND tc.table_schema = kcu.table_schema
                    WHERE tc.table_name = 'user_blocks'
                      AND tc.constraint_type = 'PRIMARY KEY'
                    ORDER BY kcu.ordinal_position
                    """
                )
            )
            assert [row[0] for row in pk_res.fetchall()] == [
                "blocker_user_id",
                "blocked_user_id",
            ]

            # Verify indexes on user_blocks exist and are valid
            idx_res = await conn.execute(
                text(
                    """
                    SELECT c.relname, i.indisvalid
                    FROM pg_index i
                    JOIN pg_class c ON c.oid = i.indexrelid
                    WHERE c.relname IN (
                        'idx_user_blocks_blocker_created',
                        'idx_user_blocks_blocked_user_id'
                    )
                    ORDER BY c.relname
                    """
                )
            )
            assert idx_res.fetchall() == [
                ("idx_user_blocks_blocked_user_id", True),
                ("idx_user_blocks_blocker_created", True),
            ]

            # Verify messages.visible_only_to_user_id column
            msg_col_res = await conn.execute(
                text(
                    """
                    SELECT data_type, is_nullable
                    FROM information_schema.columns
                    WHERE table_name = 'messages'
                      AND column_name = 'visible_only_to_user_id'
                    """
                )
            )
            assert msg_col_res.fetchone() == ("uuid", "YES")

            # Verify conversation_members.last_isolated_message_at column
            cm_col_res = await conn.execute(
                text(
                    """
                    SELECT data_type, is_nullable
                    FROM information_schema.columns
                    WHERE table_name = 'conversation_members'
                      AND column_name = 'last_isolated_message_at'
                    """
                )
            )
            assert cm_col_res.fetchone() == ("timestamp with time zone", "YES")

            # Seed minimal users + conversation to test constraints
            u1, u2, conv_id = uuid4(), uuid4(), uuid4()
            joined_at = datetime.now(UTC)
            low_id, high_id = sorted([u1, u2])
            await conn.execute(
                text(
                    """
                    INSERT INTO users (
                        id, display_name, username, username_normalized,
                        email, email_normalized, password_hash
                    )
                    VALUES
                        (
                            :u1, 'User One', 'userone_m8', 'userone_m8',
                            'u1_m8@example.com', 'u1_m8@example.com', 'hash'
                        ),
                        (
                            :u2, 'User Two', 'usertwo_m8', 'usertwo_m8',
                            'u2_m8@example.com', 'u2_m8@example.com', 'hash'
                        )
                    """
                ),
                {"u1": u1, "u2": u2},
            )
            await conn.execute(
                text(
                    """
                    INSERT INTO conversations (
                        id, type, dm_user_low_id, dm_user_high_id, created_by_user_id
                    )
                    VALUES (:cid, 'dm', :low, :high, :u1)
                    """
                ),
                {"cid": conv_id, "low": low_id, "high": high_id, "u1": u1},
            )

            # Valid block row accepted; duplicate rejected by composite PK
            await conn.execute(
                text(
                    """
                    INSERT INTO user_blocks (blocker_user_id, blocked_user_id)
                    VALUES (:u1, :u2)
                    """
                ),
                {"u1": u1, "u2": u2},
            )
            with pytest.raises(IntegrityError):
                async with conn.begin_nested():
                    await conn.execute(
                        text(
                            """
                            INSERT INTO user_blocks (blocker_user_id, blocked_user_id)
                            VALUES (:u1, :u2)
                            """
                        ),
                        {"u1": u1, "u2": u2},
                    )

            # Self-block violates ck_user_blocks_no_self_block
            with pytest.raises(IntegrityError):
                async with conn.begin_nested():
                    await conn.execute(
                        text(
                            """
                            INSERT INTO user_blocks (blocker_user_id, blocked_user_id)
                            VALUES (:u1, :u1)
                            """
                        ),
                        {"u1": u1},
                    )

            # messages.visible_only_to_user_id = sender_id accepted; != sender_id rejected
            await conn.execute(
                text(
                    """
                    INSERT INTO messages (
                        conversation_id, sender_id, body, visible_only_to_user_id
                    )
                    VALUES (:cid, :u1, 'isolated', :u1)
                    """
                ),
                {"cid": conv_id, "u1": u1},
            )
            with pytest.raises(IntegrityError):
                async with conn.begin_nested():
                    await conn.execute(
                        text(
                            """
                            INSERT INTO messages (
                                conversation_id, sender_id, body, visible_only_to_user_id
                            )
                            VALUES (:cid, :u1, 'bad', :u2)
                            """
                        ),
                        {"cid": conv_id, "u1": u1, "u2": u2},
                    )

            # conversation_members.last_isolated_message_at >= joined_at accepted; < rejected
            await conn.execute(
                text(
                    """
                    INSERT INTO conversation_members (
                        conversation_id, user_id, joined_at, last_isolated_message_at
                    )
                    VALUES (:cid, :u1, :joined_at, :iso_at)
                    """
                ),
                {"cid": conv_id, "u1": u1, "joined_at": joined_at, "iso_at": joined_at},
            )
            with pytest.raises(IntegrityError):
                async with conn.begin_nested():
                    await conn.execute(
                        text(
                            """
                            INSERT INTO conversation_members (
                                conversation_id, user_id, joined_at, last_isolated_message_at
                            )
                            VALUES (:cid, :u2, :joined_at, :before_join)
                            """
                        ),
                        {
                            "cid": conv_id,
                            "u2": u2,
                            "joined_at": joined_at,
                            "before_join": joined_at - timedelta(seconds=1),
                        },
                    )

            await conn.rollback()

        # Verify reversible downgrade to 0007_dm_hide_and_clear
        _run_alembic(migrated_database_url, "downgrade", "0007_dm_hide_and_clear")
        async with engine.connect() as conn:
            rev_down = await conn.execute(text("SELECT version_num FROM alembic_version"))
            assert rev_down.scalar_one() == "0007_dm_hide_and_clear"
            ub_table = await conn.execute(
                text(
                    """
                    SELECT table_name FROM information_schema.tables
                    WHERE table_name = 'user_blocks'
                    """
                )
            )
            assert ub_table.fetchall() == []
            msg_col_down = await conn.execute(
                text(
                    """
                    SELECT column_name FROM information_schema.columns
                    WHERE table_name = 'messages' AND column_name = 'visible_only_to_user_id'
                    """
                )
            )
            assert msg_col_down.fetchall() == []
            cm_col_down = await conn.execute(
                text(
                    """
                    SELECT column_name FROM information_schema.columns
                    WHERE table_name = 'conversation_members'
                      AND column_name = 'last_isolated_message_at'
                    """
                )
            )
            assert cm_col_down.fetchall() == []

        # Upgrade back to 0008_blocking_and_privacy and verify before returning to head
        _run_alembic(migrated_database_url, "upgrade", "0008_blocking_and_privacy")
        async with engine.connect() as conn:
            rev_up = await conn.execute(text("SELECT version_num FROM alembic_version"))
            assert rev_up.scalar_one() == "0008_blocking_and_privacy"
        _run_alembic(migrated_database_url, "upgrade", "head")
    finally:
        await engine.dispose()
