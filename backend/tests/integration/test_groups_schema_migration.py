from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent


def _run_alembic(db_url: str, *args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["DATABASE_URL"] = db_url
    env["DATABASE_MIGRATION_URL"] = db_url
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )


async def _create_user(db: AsyncSession, suffix: str) -> str:
    user_id = str(uuid4())
    await db.execute(
        text(
            """
            INSERT INTO users (id, email, email_normalized, username, username_normalized,
                               display_name, password_hash)
            VALUES (:id, :email, :email_norm, :username, :username_norm, :display_name, 'hash')
            """
        ),
        {
            "id": user_id,
            "email": f"{suffix}@example.com",
            "email_norm": f"{suffix}@example.com",
            "username": suffix,
            "username_norm": suffix.lower(),
            "display_name": f"User {suffix}",
        },
    )
    await db.flush()
    return user_id


def test_alembic_head_and_round_trip(migrated_database_url: str) -> None:
    current = _run_alembic(migrated_database_url, "current").stdout
    assert "0011_groups_creation_membership" in current

    _run_alembic(migrated_database_url, "downgrade", "0010_qa_integrity_search")
    downgraded = _run_alembic(migrated_database_url, "current").stdout
    assert "0010_qa_integrity_search" in downgraded

    _run_alembic(migrated_database_url, "upgrade", "head")
    upgraded = _run_alembic(migrated_database_url, "current").stdout
    assert "0011_groups_creation_membership" in upgraded


@pytest.mark.asyncio
async def test_group_indexes_exist(db_session: AsyncSession) -> None:
    result = await db_session.execute(
        text(
            """
            SELECT indexname
            FROM pg_indexes
            WHERE indexname IN (
                'idx_conversations_group_name_lower_trgm',
                'idx_conversation_members_active_conv'
            )
            """
        )
    )
    names = {row[0] for row in result.fetchall()}
    assert names == {
        "idx_conversations_group_name_lower_trgm",
        "idx_conversation_members_active_conv",
    }


@pytest.mark.asyncio
async def test_conversations_dm_and_group_constraints(db_session: AsyncSession) -> None:
    alice = await _create_user(db_session, "grp_c_alice")
    bob = await _create_user(db_session, "grp_c_bob")
    low, high = sorted([alice, bob])

    # Valid group row
    group_id = str(uuid4())
    await db_session.execute(
        text(
            """
            INSERT INTO conversations (id, type, created_by_user_id, group_name, group_description)
            VALUES (:id, 'group', :creator, 'Study Group', 'Algorithms')
            """
        ),
        {"id": group_id, "creator": alice},
    )
    await db_session.commit()

    # Invalid type
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO conversations (id, type, created_by_user_id)
                VALUES (:id, 'channel', :creator)
                """
            ),
            {"id": str(uuid4()), "creator": alice},
        )
        await db_session.flush()
    await db_session.rollback()

    # Group with blank name rejected
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO conversations (id, type, created_by_user_id, group_name)
                VALUES (:id, 'group', :creator, '   ')
                """
            ),
            {"id": str(uuid4()), "creator": alice},
        )
        await db_session.flush()
    await db_session.rollback()

    # Group with dm_user_low_id rejected
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO conversations (id, type, dm_user_low_id, dm_user_high_id,
                                           created_by_user_id, group_name)
                VALUES (:id, 'group', :low, :high, :creator, 'Mixed')
                """
            ),
            {"id": str(uuid4()), "low": low, "high": high, "creator": alice},
        )
        await db_session.flush()
    await db_session.rollback()

    # DM with group_name rejected
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO conversations (id, type, dm_user_low_id, dm_user_high_id,
                                           created_by_user_id, group_name)
                VALUES (:id, 'dm', :low, :high, :creator, 'Invalid DM')
                """
            ),
            {"id": str(uuid4()), "low": low, "high": high, "creator": alice},
        )
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_conversation_members_constraints(db_session: AsyncSession) -> None:
    alice = await _create_user(db_session, "grp_m_alice")
    bob = await _create_user(db_session, "grp_m_bob")
    group_id = str(uuid4())
    await db_session.execute(
        text(
            """
            INSERT INTO conversations (id, type, created_by_user_id, group_name)
            VALUES (:id, 'group', :creator, 'Members Check')
            """
        ),
        {"id": group_id, "creator": alice},
    )
    await db_session.commit()

    # Valid active admin and member
    await db_session.execute(
        text(
            """
            INSERT INTO conversation_members (conversation_id, user_id, role, status,
                                              joined_after_seq)
            VALUES (:cid, :uid, 'admin', 'active', NULL)
            """
        ),
        {"cid": group_id, "uid": alice},
    )
    await db_session.execute(
        text(
            """
            INSERT INTO conversation_members (conversation_id, user_id, role, status,
                                              joined_after_seq)
            VALUES (:cid, :uid, 'member', 'active', 0)
            """
        ),
        {"cid": group_id, "uid": bob},
    )
    await db_session.commit()

    # Invalid role
    carol = await _create_user(db_session, "grp_m_carol")
    await db_session.commit()
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO conversation_members (conversation_id, user_id, role, status)
                VALUES (:cid, :uid, 'owner', 'active')
                """
            ),
            {"cid": group_id, "uid": carol},
        )
        await db_session.flush()
    await db_session.rollback()

    # Active member with left_at set rejected
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO conversation_members (conversation_id, user_id, role, status, left_at)
                VALUES (:cid, :uid, 'member', 'active', now())
                """
            ),
            {"cid": group_id, "uid": carol},
        )
        await db_session.flush()
    await db_session.rollback()

    # Left member with null left_at rejected
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO conversation_members (conversation_id, user_id, role, status, left_at)
                VALUES (:cid, :uid, 'member', 'left', NULL)
                """
            ),
            {"cid": group_id, "uid": carol},
        )
        await db_session.flush()
    await db_session.rollback()

    # Negative joined_after_seq rejected
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO conversation_members (conversation_id, user_id, role, status,
                                                  joined_after_seq)
                VALUES (:cid, :uid, 'member', 'active', -1)
                """
            ),
            {"cid": group_id, "uid": carol},
        )
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_messages_system_notice_constraints(db_session: AsyncSession) -> None:
    alice = await _create_user(db_session, "grp_msg_alice")
    bob = await _create_user(db_session, "grp_msg_bob")
    group_id = str(uuid4())
    await db_session.execute(
        text(
            """
            INSERT INTO conversations (id, type, created_by_user_id, group_name)
            VALUES (:id, 'group', :creator, 'Notices Check')
            """
        ),
        {"id": group_id, "creator": alice},
    )
    await db_session.commit()

    # Valid group_created notice
    await db_session.execute(
        text(
            """
            INSERT INTO messages (id, conversation_id, sender_id, body, kind, system_notice_type)
            VALUES (:id, :cid, :sender, 'User grp_msg_alice created the group',
                    'system_notice', 'group_created')
            """
        ),
        {"id": str(uuid4()), "cid": group_id, "sender": alice},
    )
    await db_session.commit()

    # Valid member_added notice
    await db_session.execute(
        text(
            """
            INSERT INTO messages (id, conversation_id, sender_id, body, kind, system_notice_type,
                                  system_target_user_id)
            VALUES (:id, :cid, :sender, 'User grp_msg_alice added User grp_msg_bob',
                    'system_notice', 'member_added', :target)
            """
        ),
        {"id": str(uuid4()), "cid": group_id, "sender": alice, "target": bob},
    )
    await db_session.commit()

    # member_added without target rejected
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO messages (
                    id, conversation_id, sender_id, body, kind, system_notice_type
                )
                VALUES (:id, :cid, :sender, 'Added', 'system_notice', 'member_added')
                """
            ),
            {"id": str(uuid4()), "cid": group_id, "sender": alice},
        )
        await db_session.flush()
    await db_session.rollback()

    # group_renamed without system_new_group_name rejected
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO messages (
                    id, conversation_id, sender_id, body, kind, system_notice_type
                )
                VALUES (:id, :cid, :sender, 'Renamed', 'system_notice', 'group_renamed')
                """
            ),
            {"id": str(uuid4()), "cid": group_id, "sender": alice},
        )
        await db_session.flush()
    await db_session.rollback()

    # system_notice with edited_at rejected
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO messages (id, conversation_id, sender_id, body, kind,
                                      system_notice_type, edited_at)
                VALUES (:id, :cid, :sender, 'Created', 'system_notice', 'group_created', now())
                """
            ),
            {"id": str(uuid4()), "cid": group_id, "sender": alice},
        )
        await db_session.flush()
    await db_session.rollback()

    # user_message with system_notice_type rejected
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO messages (
                    id, conversation_id, sender_id, body, kind, system_notice_type
                )
                VALUES (:id, :cid, :sender, 'Hello', 'user_message', 'group_created')
                """
            ),
            {"id": str(uuid4()), "cid": group_id, "sender": alice},
        )
        await db_session.flush()
    await db_session.rollback()
