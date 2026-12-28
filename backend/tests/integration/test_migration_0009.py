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


async def test_migration_0009_schema_indexes_constraints_and_round_trip(
    migrated_database_url: str,
) -> None:
    _run_alembic(migrated_database_url, "downgrade", "0009_message_actions_and_search")
    engine: AsyncEngine = build_async_engine(migrated_database_url)
    try:
        async with engine.begin() as conn:
            # Verify revision is 0009_message_actions_and_search
            rev_res = await conn.execute(text("SELECT version_num FROM alembic_version"))
            assert rev_res.scalar_one() == "0009_message_actions_and_search"

            # Verify new nullable columns on messages
            cols_res = await conn.execute(
                text(
                    """
                    SELECT column_name, data_type, is_nullable
                    FROM information_schema.columns
                    WHERE table_name = 'messages'
                      AND column_name IN ('edited_at', 'deleted_at', 'quoted_message_id')
                    ORDER BY column_name
                    """
                )
            )
            cols = {row[0]: (row[1], row[2]) for row in cols_res.fetchall()}
            assert cols == {
                "deleted_at": ("timestamp with time zone", "YES"),
                "edited_at": ("timestamp with time zone", "YES"),
                "quoted_message_id": ("uuid", "YES"),
            }

            # Verify partial index idx_messages_quoted_message_id exists and is valid
            idx_res = await conn.execute(
                text(
                    """
                    SELECT c.relname, i.indisvalid, pg_get_indexdef(i.indexrelid)
                    FROM pg_index i
                    JOIN pg_class c ON c.oid = i.indexrelid
                    WHERE c.relname = 'idx_messages_quoted_message_id'
                    """
                )
            )
            idx_row = idx_res.fetchone()
            assert idx_row is not None
            assert idx_row[0] == "idx_messages_quoted_message_id"
            assert idx_row[1] is True
            assert "quoted_message_id IS NOT NULL" in str(idx_row[2])

            # Seed minimal users + conversation
            u1, u2, conv_id = uuid4(), uuid4(), uuid4()
            low_id, high_id = sorted([u1, u2])
            now = datetime.now(UTC)
            await conn.execute(
                text(
                    """
                    INSERT INTO users (
                        id, display_name, username, username_normalized,
                        email, email_normalized, password_hash
                    )
                    VALUES
                        (
                            :u1, 'User One', 'userone_m9', 'userone_m9',
                            'u1_m9@example.com', 'u1_m9@example.com', 'hash'
                        ),
                        (
                            :u2, 'User Two', 'usertwo_m9', 'usertwo_m9',
                            'u2_m9@example.com', 'u2_m9@example.com', 'hash'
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

            # Active message with edited_at >= created_at accepted
            msg_active = uuid4()
            await conn.execute(
                text(
                    """
                    INSERT INTO messages (
                        id, conversation_id, sender_id, body, created_at, edited_at
                    )
                    VALUES (:mid, :cid, :u1, 'Hello edited', :created_at, :edited_at)
                    """
                ),
                {
                    "mid": msg_active,
                    "cid": conv_id,
                    "u1": u1,
                    "created_at": now,
                    "edited_at": now + timedelta(seconds=10),
                },
            )

            # Terminal deleted message with body = '' and deleted_at >= created_at accepted
            msg_deleted = uuid4()
            await conn.execute(
                text(
                    """
                    INSERT INTO messages (
                        id, conversation_id, sender_id, body, created_at, deleted_at
                    )
                    VALUES (:mid, :cid, :u1, '', :created_at, :deleted_at)
                    """
                ),
                {
                    "mid": msg_deleted,
                    "cid": conv_id,
                    "u1": u1,
                    "created_at": now,
                    "deleted_at": now + timedelta(seconds=20),
                },
            )

            # Valid reply quoting msg_active accepted
            msg_reply = uuid4()
            await conn.execute(
                text(
                    """
                    INSERT INTO messages (
                        id, conversation_id, sender_id, body, created_at, quoted_message_id
                    )
                    VALUES (:mid, :cid, :u2, 'Replying', :created_at, :qid)
                    """
                ),
                {
                    "mid": msg_reply,
                    "cid": conv_id,
                    "u2": u2,
                    "created_at": now,
                    "qid": msg_active,
                },
            )

            # Active message with empty/blank body violates ck_messages_body_active_or_deleted
            with pytest.raises(IntegrityError):
                async with conn.begin_nested():
                    await conn.execute(
                        text(
                            """
                            INSERT INTO messages (conversation_id, sender_id, body, created_at)
                            VALUES (:cid, :u1, '   ', :created_at)
                            """
                        ),
                        {"cid": conv_id, "u1": u1, "created_at": now},
                    )

            # Deleted message with non-empty body violates ck_messages_body_active_or_deleted
            with pytest.raises(IntegrityError):
                async with conn.begin_nested():
                    await conn.execute(
                        text(
                            """
                            INSERT INTO messages (
                                conversation_id, sender_id, body, created_at, deleted_at
                            )
                            VALUES (:cid, :u1, 'still here', :created_at, :deleted_at)
                            """
                        ),
                        {
                            "cid": conv_id,
                            "u1": u1,
                            "created_at": now,
                            "deleted_at": now + timedelta(seconds=5),
                        },
                    )

            # edited_at < created_at violates ck_messages_edited_after_created
            with pytest.raises(IntegrityError):
                async with conn.begin_nested():
                    await conn.execute(
                        text(
                            """
                            INSERT INTO messages (
                                conversation_id, sender_id, body, created_at, edited_at
                            )
                            VALUES (:cid, :u1, 'bad edit time', :created_at, :edited_at)
                            """
                        ),
                        {
                            "cid": conv_id,
                            "u1": u1,
                            "created_at": now,
                            "edited_at": now - timedelta(seconds=1),
                        },
                    )

            # deleted_at < created_at violates ck_messages_deleted_after_created
            with pytest.raises(IntegrityError):
                async with conn.begin_nested():
                    await conn.execute(
                        text(
                            """
                            INSERT INTO messages (
                                conversation_id, sender_id, body, created_at, deleted_at
                            )
                            VALUES (:cid, :u1, '', :created_at, :deleted_at)
                            """
                        ),
                        {
                            "cid": conv_id,
                            "u1": u1,
                            "created_at": now,
                            "deleted_at": now - timedelta(seconds=1),
                        },
                    )

            # Self-quote violates ck_messages_no_self_quote
            self_id = uuid4()
            with pytest.raises(IntegrityError):
                async with conn.begin_nested():
                    await conn.execute(
                        text(
                            """
                            INSERT INTO messages (
                                id, conversation_id, sender_id, body, created_at, quoted_message_id
                            )
                            VALUES (:mid, :cid, :u1, 'self quote', :created_at, :mid)
                            """
                        ),
                        {"mid": self_id, "cid": conv_id, "u1": u1, "created_at": now},
                    )

            await conn.rollback()

        # Verify reversible downgrade to 0008_blocking_and_privacy
        _run_alembic(migrated_database_url, "downgrade", "0008_blocking_and_privacy")
        async with engine.connect() as conn:
            rev_down = await conn.execute(text("SELECT version_num FROM alembic_version"))
            assert rev_down.scalar_one() == "0008_blocking_and_privacy"
            cols_down = await conn.execute(
                text(
                    """
                    SELECT column_name FROM information_schema.columns
                    WHERE table_name = 'messages'
                      AND column_name IN ('edited_at', 'deleted_at', 'quoted_message_id')
                    """
                )
            )
            assert cols_down.fetchall() == []
            idx_down = await conn.execute(
                text(
                    """
                    SELECT c.relname FROM pg_class c
                    WHERE c.relname = 'idx_messages_quoted_message_id'
                    """
                )
            )
            assert idx_down.fetchall() == []

        # Upgrade back to 0009_message_actions_and_search, then restore head
        _run_alembic(migrated_database_url, "upgrade", "0009_message_actions_and_search")
        async with engine.connect() as conn:
            rev_up = await conn.execute(text("SELECT version_num FROM alembic_version"))
            assert rev_up.scalar_one() == "0009_message_actions_and_search"
    finally:
        _run_alembic(migrated_database_url, "upgrade", "head")
        await engine.dispose()
