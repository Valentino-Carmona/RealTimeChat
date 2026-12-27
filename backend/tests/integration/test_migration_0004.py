from __future__ import annotations

import os
import subprocess
import sys
from datetime import UTC, datetime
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


async def test_migration_0004_columns_indexes_constraints_and_round_trip(
    migrated_database_url: str,
) -> None:
    _run_alembic(migrated_database_url, "upgrade", "head")
    engine: AsyncEngine = build_async_engine(migrated_database_url)
    try:
        async with engine.begin() as conn:
            # Verify columns exist and are nullable
            cols_res = await conn.execute(
                text(
                    """
                    SELECT column_name, data_type, is_nullable
                    FROM information_schema.columns
                    WHERE table_name = 'conversation_members'
                      AND column_name IN ('last_read_seq', 'last_read_at')
                    ORDER BY column_name
                    """
                )
            )
            cols = {row[0]: (row[1], row[2]) for row in cols_res.fetchall()}
            assert cols == {
                "last_read_at": ("timestamp with time zone", "YES"),
                "last_read_seq": ("bigint", "YES"),
            }

            # Verify new indexes exist and are valid (CREATE INDEX CONCURRENTLY)
            idx_res = await conn.execute(
                text(
                    """
                    SELECT c.relname, i.indisvalid
                    FROM pg_index i
                    JOIN pg_class c ON c.oid = i.indexrelid
                    WHERE c.relname IN (
                        'idx_conversations_effective_activity',
                        'idx_messages_conversation_seq_sender'
                    )
                    ORDER BY c.relname
                    """
                )
            )
            idx_rows = idx_res.fetchall()
            assert idx_rows == [
                ("idx_conversations_effective_activity", True),
                ("idx_messages_conversation_seq_sender", True),
            ]

            # Seed minimal users + conversation + member inside transaction (cleaned up at end)
            u1, u2, conv_id = uuid4(), uuid4(), uuid4()
            now_utc = datetime.now(UTC)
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
                            :u1, 'User One', 'userone_m4', 'userone_m4',
                            'u1_m4@example.com', 'u1_m4@example.com', 'hash'
                        ),
                        (
                            :u2, 'User Two', 'usertwo_m4', 'usertwo_m4',
                            'u2_m4@example.com', 'u2_m4@example.com', 'hash'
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
            await conn.execute(
                text(
                    """
                    INSERT INTO conversation_members (
                        conversation_id, user_id, last_read_seq, last_read_at
                    )
                    VALUES (:cid, :u1, 0, :now_utc)
                    """
                ),
                {"cid": conv_id, "u1": u1, "now_utc": now_utc},
            )

            # Negative last_read_seq must violate ck_conversation_members_last_read_seq_nonneg
            with pytest.raises(IntegrityError):
                async with conn.begin_nested():
                    await conn.execute(
                        text(
                            """
                            INSERT INTO conversation_members (
                                conversation_id, user_id, last_read_seq
                            )
                            VALUES (:cid, :u2, -1)
                            """
                        ),
                        {"cid": conv_id, "u2": u2},
                    )

            # last_read_at without last_read_seq must violate the pairing check constraint
            with pytest.raises(IntegrityError):
                async with conn.begin_nested():
                    await conn.execute(
                        text(
                            """
                            INSERT INTO conversation_members (
                                conversation_id, user_id, last_read_seq, last_read_at
                            )
                            VALUES (:cid, :u2, NULL, :now_utc)
                            """
                        ),
                        {"cid": conv_id, "u2": u2, "now_utc": now_utc},
                    )

            # last_read_at earlier than joined_at must violate the temporal check constraint
            with pytest.raises(IntegrityError):
                async with conn.begin_nested():
                    await conn.execute(
                        text(
                            """
                            INSERT INTO conversation_members (
                                conversation_id, user_id, joined_at, last_read_seq, last_read_at
                            )
                            VALUES (
                                :cid, :u2, :now_utc, 1,
                                CAST(:now_utc AS timestamptz) - interval '1 minute'
                            )
                            """
                        ),
                        {"cid": conv_id, "u2": u2, "now_utc": now_utc},
                    )

            # Roll back seeded rows
            await conn.rollback()

        # Verify reversible downgrade to 0003 and upgrade back to head
        _run_alembic(migrated_database_url, "downgrade", "0003_direct_messages_messages")
        async with engine.connect() as conn:
            cols_after_down = await conn.execute(
                text(
                    """
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_name = 'conversation_members'
                      AND column_name IN ('last_read_seq', 'last_read_at')
                    """
                )
            )
            assert cols_after_down.fetchall() == []
            idx_after_down = await conn.execute(
                text(
                    """
                    SELECT indexname
                    FROM pg_indexes
                    WHERE indexname IN (
                        'idx_conversations_effective_activity',
                        'idx_messages_conversation_seq_sender'
                    )
                    """
                )
            )
            assert idx_after_down.fetchall() == []

        _run_alembic(migrated_database_url, "upgrade", "head")
        async with engine.connect() as conn:
            cols_after_up = await conn.execute(
                text(
                    """
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_name = 'conversation_members'
                      AND column_name IN ('last_read_seq', 'last_read_at')
                    ORDER BY column_name
                    """
                )
            )
            assert [r[0] for r in cols_after_up.fetchall()] == ["last_read_at", "last_read_seq"]
            trgm_idx = await conn.execute(
                text(
                    """
                    SELECT c.relname, i.indisvalid
                    FROM pg_index i
                    JOIN pg_class c ON c.oid = i.indexrelid
                    WHERE c.relname IN (
                        'idx_users_username_norm_trgm',
                        'idx_users_display_name_lower_trgm'
                    )
                    ORDER BY c.relname
                    """
                )
            )
            assert trgm_idx.fetchall() == [
                ("idx_users_display_name_lower_trgm", True),
                ("idx_users_username_norm_trgm", True),
            ]
    finally:
        await engine.dispose()
