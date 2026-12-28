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


async def test_migration_0007_columns_indexes_constraints_and_round_trip(
    migrated_database_url: str,
) -> None:
    _run_alembic(migrated_database_url, "downgrade", "0007_dm_hide_and_clear")
    engine: AsyncEngine = build_async_engine(migrated_database_url)
    try:
        async with engine.begin() as conn:
            # Verify target revision is 0007_dm_hide_and_clear
            rev_res = await conn.execute(text("SELECT version_num FROM alembic_version"))
            assert rev_res.scalar_one() == "0007_dm_hide_and_clear"

            # Verify new columns exist with expected types, nullability, and default
            cols_res = await conn.execute(
                text(
                    """
                    SELECT column_name, data_type, is_nullable, column_default
                    FROM information_schema.columns
                    WHERE table_name = 'conversation_members'
                      AND column_name IN ('is_hidden', 'cleared_at', 'cleared_before_seq')
                    ORDER BY column_name
                    """
                )
            )
            cols = {row[0]: (row[1], row[2], row[3]) for row in cols_res.fetchall()}
            assert cols["cleared_at"] == ("timestamp with time zone", "YES", None)
            assert cols["cleared_before_seq"] == ("bigint", "YES", None)
            assert cols["is_hidden"][0] == "boolean"
            assert cols["is_hidden"][1] == "NO"
            assert cols["is_hidden"][2] is not None
            assert "false" in cols["is_hidden"][2].lower()

            # Verify partial visible-membership index exists and is valid
            idx_res = await conn.execute(
                text(
                    """
                    SELECT c.relname, i.indisvalid, pg_get_expr(i.indpred, i.indrelid)
                    FROM pg_index i
                    JOIN pg_class c ON c.oid = i.indexrelid
                    WHERE c.relname = 'idx_conversation_members_user_visible'
                    """
                )
            )
            idx_row = idx_res.fetchone()
            assert idx_row is not None
            assert idx_row[0] == "idx_conversation_members_user_visible"
            assert idx_row[1] is True
            assert idx_row[2] is not None
            assert "is_hidden" in idx_row[2].lower()
            assert "false" in idx_row[2].lower()

            # Seed minimal users + conversation to test defaults and check constraints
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
                            :u1, 'User One', 'userone_m7', 'userone_m7',
                            'u1_m7@example.com', 'u1_m7@example.com', 'hash'
                        ),
                        (
                            :u2, 'User Two', 'usertwo_m7', 'usertwo_m7',
                            'u2_m7@example.com', 'u2_m7@example.com', 'hash'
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

            # Default is_hidden is FALSE; valid paired (cleared_at, cleared_before_seq) accepted
            await conn.execute(
                text(
                    """
                    INSERT INTO conversation_members (
                        conversation_id, user_id, cleared_at, cleared_before_seq
                    )
                    VALUES (:cid, :u1, :now_utc, 0)
                    """
                ),
                {"cid": conv_id, "u1": u1, "now_utc": now_utc},
            )
            default_res = await conn.execute(
                text(
                    """
                    SELECT is_hidden FROM conversation_members
                    WHERE conversation_id = :cid AND user_id = :u1
                    """
                ),
                {"cid": conv_id, "u1": u1},
            )
            assert default_res.scalar_one() is False

            # Negative cleared_before_seq violates ck_conversation_members_cleared_before_seq_nonneg
            with pytest.raises(IntegrityError):
                async with conn.begin_nested():
                    await conn.execute(
                        text(
                            """
                            INSERT INTO conversation_members (
                                conversation_id, user_id, cleared_at, cleared_before_seq
                            )
                            VALUES (:cid, :u2, :now_utc, -1)
                            """
                        ),
                        {"cid": conv_id, "u2": u2, "now_utc": now_utc},
                    )

            # cleared_at without cleared_before_seq violates ck_conversation_members_cleared_pair
            with pytest.raises(IntegrityError):
                async with conn.begin_nested():
                    await conn.execute(
                        text(
                            """
                            INSERT INTO conversation_members (
                                conversation_id, user_id, cleared_at, cleared_before_seq
                            )
                            VALUES (:cid, :u2, :now_utc, NULL)
                            """
                        ),
                        {"cid": conv_id, "u2": u2, "now_utc": now_utc},
                    )

            # cleared_before_seq without cleared_at violates ck_conversation_members_cleared_pair
            with pytest.raises(IntegrityError):
                async with conn.begin_nested():
                    await conn.execute(
                        text(
                            """
                            INSERT INTO conversation_members (
                                conversation_id, user_id, cleared_at, cleared_before_seq
                            )
                            VALUES (:cid, :u2, NULL, 0)
                            """
                        ),
                        {"cid": conv_id, "u2": u2},
                    )

            await conn.rollback()

        # Verify reversible downgrade to 0006_read_state_temporal_check
        _run_alembic(migrated_database_url, "downgrade", "0006_read_state_temporal_check")
        async with engine.connect() as conn:
            rev_down = await conn.execute(text("SELECT version_num FROM alembic_version"))
            assert rev_down.scalar_one() == "0006_read_state_temporal_check"
            cols_after_down = await conn.execute(
                text(
                    """
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_name = 'conversation_members'
                      AND column_name IN ('is_hidden', 'cleared_at', 'cleared_before_seq')
                    """
                )
            )
            assert cols_after_down.fetchall() == []
            idx_after_down = await conn.execute(
                text(
                    """
                    SELECT indexname
                    FROM pg_indexes
                    WHERE indexname = 'idx_conversation_members_user_visible'
                    """
                )
            )
            assert idx_after_down.fetchall() == []

        # Upgrade back to 0007_dm_hide_and_clear and verify schema before returning to head
        _run_alembic(migrated_database_url, "upgrade", "0007_dm_hide_and_clear")
        async with engine.connect() as conn:
            rev_up = await conn.execute(text("SELECT version_num FROM alembic_version"))
            assert rev_up.scalar_one() == "0007_dm_hide_and_clear"
            cols_after_up = await conn.execute(
                text(
                    """
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_name = 'conversation_members'
                      AND column_name IN ('is_hidden', 'cleared_at', 'cleared_before_seq')
                    ORDER BY column_name
                    """
                )
            )
            assert [r[0] for r in cols_after_up.fetchall()] == [
                "cleared_at",
                "cleared_before_seq",
                "is_hidden",
            ]
            idx_after_up = await conn.execute(
                text(
                    """
                    SELECT c.relname, i.indisvalid
                    FROM pg_index i
                    JOIN pg_class c ON c.oid = i.indexrelid
                    WHERE c.relname = 'idx_conversation_members_user_visible'
                    """
                )
            )
            assert idx_after_up.fetchall() == [("idx_conversation_members_user_visible", True)]
        _run_alembic(migrated_database_url, "upgrade", "head")
    finally:
        await engine.dispose()
