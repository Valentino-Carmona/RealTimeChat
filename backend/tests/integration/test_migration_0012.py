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


def test_alembic_0012_round_trip(migrated_database_url: str) -> None:
    current = _run_alembic(migrated_database_url, "current").stdout
    assert "0016_receipt_status_inv4_check" in current

    _run_alembic(migrated_database_url, "downgrade", "0011_groups_creation_membership")
    downgraded = _run_alembic(migrated_database_url, "current").stdout
    assert "0011_groups_creation_membership" in downgraded

    _run_alembic(migrated_database_url, "upgrade", "0012_groups_gov_departures")
    at_0012 = _run_alembic(migrated_database_url, "current").stdout
    assert "0012_groups_gov_departures" in at_0012

    _run_alembic(migrated_database_url, "upgrade", "head")
    upgraded = _run_alembic(migrated_database_url, "current").stdout
    assert "0016_receipt_status_inv4_check" in upgraded


@pytest.mark.asyncio
async def test_migration_0012_indexes_and_dropped_constraint(db_session: AsyncSession) -> None:
    idx_res = await db_session.execute(
        text(
            """
            SELECT indexname
            FROM pg_indexes
            WHERE indexname IN ('uq_gmi_one_open_interval', 'idx_gmi_conv_user_visible')
            """
        )
    )
    assert {row[0] for row in idx_res.fetchall()} == {
        "uq_gmi_one_open_interval",
        "idx_gmi_conv_user_visible",
    }

    ck_res = await db_session.execute(
        text(
            """
            SELECT conname
            FROM pg_constraint
            WHERE conname = 'ck_conversation_members_last_read_after_join'
            """
        )
    )
    assert ck_res.fetchone() is None


@pytest.mark.asyncio
async def test_group_membership_intervals_constraints(db_session: AsyncSession) -> None:
    alice = await _create_user(db_session, "gmi_alice")
    bob = await _create_user(db_session, "gmi_bob")
    group_id = str(uuid4())
    now = datetime.now(UTC)
    await db_session.execute(
        text(
            """
            INSERT INTO conversations (id, type, created_by_user_id, group_name, created_at)
            VALUES (:id, 'group', :creator, 'Interval Test', :now)
            """
        ),
        {"id": group_id, "creator": alice, "now": now},
    )
    await db_session.execute(
        text(
            """
            INSERT INTO conversation_members (conversation_id, user_id, role, status, joined_at)
            VALUES (:cid, :uid, 'admin', 'active', :now)
            """
        ),
        {"cid": group_id, "uid": alice, "now": now},
    )
    await db_session.execute(
        text(
            """
            INSERT INTO conversation_members (conversation_id, user_id, role, status, joined_at)
            VALUES (:cid, :uid, 'member', 'active', :now)
            """
        ),
        {"cid": group_id, "uid": bob, "now": now},
    )
    await db_session.commit()

    # Valid open interval
    await db_session.execute(
        text(
            """
            INSERT INTO group_membership_intervals
                (conversation_id, user_id, start_seq, start_at, end_seq, end_at, is_discarded)
            VALUES (:cid, :uid, 0, :start_at, NULL, NULL, FALSE)
            """
        ),
        {"cid": group_id, "uid": alice, "start_at": now},
    )
    await db_session.commit()

    # Duplicate open non-discarded interval rejected by uq_gmi_one_open_interval
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO group_membership_intervals
                    (conversation_id, user_id, start_seq, start_at, end_seq, end_at, is_discarded)
                VALUES (:cid, :uid, 5, :start_at, NULL, NULL, FALSE)
                """
            ),
            {"cid": group_id, "uid": alice, "start_at": now + timedelta(seconds=1)},
        )
        await db_session.flush()
    await db_session.rollback()

    # Closed interval allowed alongside open interval
    await db_session.execute(
        text(
            """
            INSERT INTO group_membership_intervals
                (conversation_id, user_id, start_seq, start_at, end_seq, end_at, is_discarded)
            VALUES (:cid, :uid, 0, :start_at, 10, :end_at, FALSE)
            """
        ),
        {"cid": group_id, "uid": bob, "start_at": now, "end_at": now + timedelta(seconds=5)},
    )
    await db_session.execute(
        text(
            """
            INSERT INTO group_membership_intervals
                (conversation_id, user_id, start_seq, start_at, end_seq, end_at, is_discarded)
            VALUES (:cid, :uid, 20, :start_at, NULL, NULL, FALSE)
            """
        ),
        {"cid": group_id, "uid": bob, "start_at": now + timedelta(seconds=10)},
    )
    await db_session.commit()

    # Negative start_seq rejected
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO group_membership_intervals
                    (conversation_id, user_id, start_seq, start_at)
                VALUES (:cid, :uid, -1, :start_at)
                """
            ),
            {"cid": group_id, "uid": bob, "start_at": now},
        )
        await db_session.flush()
    await db_session.rollback()

    # Mismatched end_seq / end_at pair rejected
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO group_membership_intervals
                    (conversation_id, user_id, start_seq, start_at, end_seq, end_at)
                VALUES (:cid, :uid, 0, :start_at, 5, NULL)
                """
            ),
            {"cid": group_id, "uid": bob, "start_at": now},
        )
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_conversation_members_0012_columns_and_checks(db_session: AsyncSession) -> None:
    alice = await _create_user(db_session, "cm12_alice")
    bob = await _create_user(db_session, "cm12_bob")
    group_id = str(uuid4())
    earlier = datetime.now(UTC) - timedelta(hours=1)
    now = datetime.now(UTC)
    await db_session.execute(
        text(
            """
            INSERT INTO conversations (id, type, created_by_user_id, group_name, created_at)
            VALUES (:id, 'group', :creator, 'CM 0012', :earlier)
            """
        ),
        {"id": group_id, "creator": alice, "earlier": earlier},
    )
    await db_session.commit()

    # Re-added active member with last_read_at < joined_at is ALLOWED (ck dropped)
    await db_session.execute(
        text(
            """
            INSERT INTO conversation_members
                (conversation_id, user_id, role, status, joined_at, last_read_seq, last_read_at)
            VALUES (:cid, :uid, 'member', 'active', :joined_at, 5, :last_read_at)
            """
        ),
        {"cid": group_id, "uid": alice, "joined_at": now, "last_read_at": earlier},
    )
    await db_session.commit()

    # Verify joined_order_seq is auto-populated and positive
    seq_res = await db_session.execute(
        text(
            "SELECT joined_order_seq FROM conversation_members "
            "WHERE conversation_id = :cid AND user_id = :uid"
        ),
        {"cid": group_id, "uid": alice},
    )
    seq_val = seq_res.scalar_one()
    assert isinstance(seq_val, int) and seq_val > 0

    # Active member with departed_group_name_snapshot set is rejected
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO conversation_members
                    (conversation_id, user_id, role, status, joined_at,
                     departed_group_name_snapshot)
                VALUES (:cid, :uid, 'member', 'active', :now, 'Frozen')
                """
            ),
            {"cid": group_id, "uid": bob, "now": now},
        )
        await db_session.flush()
    await db_session.rollback()

    # Valid departed member with snapshot, activity, and sidebar_removed_at
    await db_session.execute(
        text(
            """
            INSERT INTO conversation_members
                (conversation_id, user_id, role, status, joined_at, left_at,
                 departed_group_name_snapshot, departed_last_activity_at, sidebar_removed_at)
            VALUES (:cid, :uid, 'member', 'left', :earlier, :now, 'Old Name', :now, :now)
            """
        ),
        {"cid": group_id, "uid": bob, "earlier": earlier, "now": now},
    )
    await db_session.commit()

    # sidebar_removed_at before left_at rejected
    carol = await _create_user(db_session, "cm12_carol")
    await db_session.commit()
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO conversation_members
                    (conversation_id, user_id, role, status, joined_at, left_at, sidebar_removed_at)
                VALUES (:cid, :uid, 'member', 'removed', :earlier, :now, :earlier)
                """
            ),
            {"cid": group_id, "uid": carol, "earlier": earlier, "now": now},
        )
        await db_session.flush()
    await db_session.rollback()

    # Non-positive joined_order_seq rejected
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO conversation_members
                    (conversation_id, user_id, role, status, joined_at, joined_order_seq)
                VALUES (:cid, :uid, 'member', 'active', :now, 0)
                """
            ),
            {"cid": group_id, "uid": carol, "now": now},
        )
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_messages_system_notice_target_0012(db_session: AsyncSession) -> None:
    alice = await _create_user(db_session, "msg12_alice")
    bob = await _create_user(db_session, "msg12_bob")
    group_id = str(uuid4())
    await db_session.execute(
        text(
            """
            INSERT INTO conversations (id, type, created_by_user_id, group_name)
            VALUES (:id, 'group', :creator, 'Notices 0012')
            """
        ),
        {"id": group_id, "creator": alice},
    )
    await db_session.commit()

    # member_removed without target rejected
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO messages (
                    id, conversation_id, sender_id, body, kind, system_notice_type
                )
                VALUES (:id, :cid, :sender, 'Removed', 'system_notice', 'member_removed')
                """
            ),
            {"id": str(uuid4()), "cid": group_id, "sender": alice},
        )
        await db_session.flush()
    await db_session.rollback()

    # member_demoted without target rejected
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                """
                INSERT INTO messages (
                    id, conversation_id, sender_id, body, kind, system_notice_type
                )
                VALUES (:id, :cid, :sender, 'Demoted', 'system_notice', 'member_demoted')
                """
            ),
            {"id": str(uuid4()), "cid": group_id, "sender": alice},
        )
        await db_session.flush()
    await db_session.rollback()

    # member_left without target allowed
    await db_session.execute(
        text(
            """
            INSERT INTO messages (id, conversation_id, sender_id, body, kind, system_notice_type)
            VALUES (:id, :cid, :sender, 'Alice left', 'system_notice', 'member_left')
            """
        ),
        {"id": str(uuid4()), "cid": group_id, "sender": alice},
    )
    # member_promoted without target allowed (automatic succession)
    await db_session.execute(
        text(
            """
            INSERT INTO messages (id, conversation_id, sender_id, body, kind, system_notice_type)
            VALUES (:id, :cid, :sender, 'Bob became Admin', 'system_notice', 'member_promoted')
            """
        ),
        {"id": str(uuid4()), "cid": group_id, "sender": bob},
    )
    # member_promoted with target allowed (manual promotion)
    await db_session.execute(
        text(
            """
            INSERT INTO messages (id, conversation_id, sender_id, body, kind, system_notice_type,
                                  system_target_user_id)
            VALUES (:id, :cid, :sender, 'Alice promoted Bob to Admin', 'system_notice',
                    'member_promoted', :target)
            """
        ),
        {"id": str(uuid4()), "cid": group_id, "sender": alice, "target": bob},
    )
    await db_session.commit()
