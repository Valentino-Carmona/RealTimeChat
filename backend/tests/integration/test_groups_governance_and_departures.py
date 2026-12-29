from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounts.domain.entities import normalize_directory_query
from app.modules.blocking.infrastructure.repository import BlockingRepository
from app.modules.conversations.infrastructure.repository import ConversationsRepository
from app.modules.messaging.infrastructure.repository import MessagingRepository


async def _register_and_login(
    client: AsyncClient,
    *,
    email: str,
    username: str,
    display_name: str,
) -> tuple[UUID, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "username": username,
            "display_name": display_name,
            "password": "Password123!",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return UUID(data["user"]["id"]), data["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_create_group_opens_initial_visibility_intervals(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    alice_id, alice_tok = await _register_and_login(
        client, email="f_iv_alice@example.com", username="f_iv_alice", display_name="Alice"
    )
    bob_id, _ = await _register_and_login(
        client, email="f_iv_bob@example.com", username="f_iv_bob", display_name="Bob"
    )
    create_resp = await client.post(
        "/api/v1/conversations/groups",
        headers=_auth(alice_tok),
        json={"name": "Initial Intervals", "member_ids": [str(bob_id)]},
    )
    assert create_resp.status_code == 201, create_resp.text
    cid = UUID(create_resp.json()["conversation"]["id"])

    rows = (
        await db_session.execute(
            text(
                """
                SELECT user_id, start_seq, end_seq, is_discarded
                FROM group_membership_intervals
                WHERE conversation_id = :cid
                ORDER BY user_id
                """
            ),
            {"cid": cid},
        )
    ).all()
    assert len(rows) == 2
    by_user = {r.user_id: r for r in rows}
    assert by_user[alice_id].start_seq == 0
    assert by_user[alice_id].end_seq is None
    assert by_user[alice_id].is_discarded is False
    assert by_user[bob_id].start_seq == 0
    assert by_user[bob_id].end_seq is None
    assert by_user[bob_id].is_discarded is False


@pytest.mark.asyncio
async def test_multi_interval_feed_search_quotes_and_dm_only_unhide(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    alice_id, alice_tok = await _register_and_login(
        client, email="f_mi_alice@example.com", username="f_mi_alice", display_name="Alice"
    )
    bob_id, bob_tok = await _register_and_login(
        client, email="f_mi_bob@example.com", username="f_mi_bob", display_name="Bob"
    )
    create_resp = await client.post(
        "/api/v1/conversations/groups",
        headers=_auth(alice_tok),
        json={
            "name": "Multi Interval",
            "description": "Original Desc",
            "member_ids": [str(bob_id)],
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    cid = UUID(create_resp.json()["conversation"]["id"])

    # Pre-departure message m1
    m1_resp = await client.post(
        f"/api/v1/conversations/{cid}/messages",
        headers=_auth(alice_tok),
        json={"body": "pre departure alpha token"},
    )
    assert m1_resp.status_code == 201, m1_resp.text
    m1_id = UUID(m1_resp.json()["id"])
    m1_seq = int(m1_resp.json()["seq"])

    # Absence-gap message m2 (sent while Bob is absent)
    m2_resp = await client.post(
        f"/api/v1/conversations/{cid}/messages",
        headers=_auth(alice_tok),
        json={"body": "gap secret beta token"},
    )
    assert m2_resp.status_code == 201, m2_resp.text
    m2_id = UUID(m2_resp.json()["id"])
    m2_seq = int(m2_resp.json()["seq"])

    # Re-join message m3
    m3_resp = await client.post(
        f"/api/v1/conversations/{cid}/messages",
        headers=_auth(alice_tok),
        json={"body": "post rejoin gamma token", "quoted_message_id": str(m2_id)},
    )
    assert m3_resp.status_code == 201, m3_resp.text
    m3_id = UUID(m3_resp.json()["id"])
    m3_seq = int(m3_resp.json()["seq"])

    now = datetime.now(UTC)
    t_early = now - timedelta(hours=1)
    t_rejoin = now - timedelta(minutes=5)

    # Set Bob's intervals directly to simulate departure after m1 and rejoin before m3
    await db_session.execute(
        text(
            "DELETE FROM group_membership_intervals WHERE conversation_id = :cid AND user_id = :uid"
        ),
        {"cid": cid, "uid": bob_id},
    )
    await db_session.execute(
        text(
            """
            INSERT INTO group_membership_intervals
                (conversation_id, user_id, start_seq, start_at, end_seq, end_at, is_discarded)
            VALUES
                (:cid, :uid, 0, :t_early, :end_seq, :t_mid, FALSE),
                (:cid, :uid, :rejoin_after, :t_rejoin, NULL, NULL, FALSE)
            """
        ),
        {
            "cid": cid,
            "uid": bob_id,
            "t_early": t_early,
            "end_seq": m1_seq,
            "t_mid": t_early + timedelta(minutes=1),
            "rejoin_after": m2_seq,
            "t_rejoin": t_rejoin,
        },
    )
    # Also ensure m1/m2/m3 timestamps satisfy the interval start_at bounds
    await db_session.execute(
        text("UPDATE messages SET created_at = :ts WHERE id = :id"),
        {"id": m1_id, "ts": t_early + timedelta(seconds=10)},
    )
    await db_session.execute(
        text("UPDATE messages SET created_at = :ts WHERE id = :id"),
        {"id": m2_id, "ts": t_early + timedelta(minutes=10)},
    )
    await db_session.execute(
        text("UPDATE messages SET created_at = :ts WHERE id = :id"),
        {"id": m3_id, "ts": t_rejoin + timedelta(seconds=10)},
    )
    await db_session.execute(
        text(
            """
            UPDATE conversation_members
            SET joined_at = :t_rejoin, joined_after_seq = :rejoin_after
            WHERE conversation_id = :cid AND user_id = :uid
            """
        ),
        {"cid": cid, "uid": bob_id, "t_rejoin": t_rejoin, "rejoin_after": m2_seq},
    )
    await db_session.commit()

    conv_repo = ConversationsRepository(db_session)
    msg_repo = MessagingRepository(db_session, blocking_queries=BlockingRepository(db_session))
    bob_vis = await conv_repo.get_participant_visibility(conversation_id=cid, user_id=bob_id)
    assert bob_vis is not None
    assert bob_vis.visibility_intervals is not None
    assert len(bob_vis.visibility_intervals) == 2

    # Feed excludes m2 (gap), includes m1 and m3, hides m3's quote of m2
    page, _ = await msg_repo.list_messages_page(
        conversation_id=cid,
        limit=50,
        before=None,
        visibility=bob_vis,
        viewer_id=bob_id,
    )
    seqs = [m.seq for m in page]
    assert m1_seq in seqs
    assert m2_seq not in seqs
    assert m3_seq in seqs
    m3_item = next(m for m in page if m.id == m3_id)
    assert m3_item.quoted_message is not None
    assert m3_item.quoted_message.is_visible_to_viewer is False
    assert m3_item.quoted_message.body_snippet is None

    # Search finds m1 and m3, never m2
    assert (
        await msg_repo.search_messages(
            conversation_id=cid, viewer_id=bob_id, visibility=bob_vis, query="alpha"
        )
    ).total_matches == 1
    assert (
        await msg_repo.search_messages(
            conversation_id=cid, viewer_id=bob_id, visibility=bob_vis, query="beta"
        )
    ).total_matches == 0
    assert (
        await msg_repo.search_messages(
            conversation_id=cid, viewer_id=bob_id, visibility=bob_vis, query="gamma"
        )
    ).total_matches == 1

    # Bob can quote kept pre-departure message m1
    quote_resp = await client.post(
        f"/api/v1/conversations/{cid}/messages",
        headers=_auth(bob_tok),
        json={"body": "quoting kept pre-departure", "quoted_message_id": str(m1_id)},
    )
    assert quote_resp.status_code == 201, quote_resp.text

    # _resolve_latest_for_viewers includes Bob for kept pre-departure message m1
    recipient_ids, _ = await msg_repo._resolve_latest_for_viewers(
        conversation_id=cid,
        message_id=m1_id,
        message_created_at=t_early + timedelta(seconds=10),
        message_seq=m1_seq,
        isolated_to_sender=False,
        sender_id=alice_id,
    )
    assert bob_id in recipient_ids

    # DM-only auto-unhide: mark Bob sidebar-removed departed group, Alice sends msg -> stays hidden
    await db_session.execute(
        text(
            """
            UPDATE conversation_members
            SET status = 'left',
                left_at = :left_at,
                departed_group_name_snapshot = 'Multi Interval',
                departed_last_activity_at = :left_at,
                sidebar_removed_at = :left_at,
                is_hidden = TRUE
            WHERE conversation_id = :cid AND user_id = :uid
            """
        ),
        {"cid": cid, "uid": bob_id, "left_at": now},
    )
    await db_session.commit()
    after_resp = await client.post(
        f"/api/v1/conversations/{cid}/messages",
        headers=_auth(alice_tok),
        json={"body": "after bob removed from sidebar"},
    )
    assert after_resp.status_code == 201
    is_hidden = (
        await db_session.execute(
            text(
                "SELECT is_hidden FROM conversation_members "
                "WHERE conversation_id = :cid AND user_id = :uid"
            ),
            {"cid": cid, "uid": bob_id},
        )
    ).scalar_one()
    assert is_hidden is True


@pytest.mark.asyncio
async def test_departed_group_projections_and_sidebar_removed_404(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    _, alice_tok = await _register_and_login(
        client, email="f_dep_alice@example.com", username="f_dep_alice", display_name="Alice"
    )
    bob_id, bob_tok = await _register_and_login(
        client, email="f_dep_bob@example.com", username="f_dep_bob", display_name="Bob"
    )
    create_resp = await client.post(
        "/api/v1/conversations/groups",
        headers=_auth(alice_tok),
        json={
            "name": "Original Frozen Name",
            "description": "Secret Desc",
            "member_ids": [str(bob_id)],
        },
    )
    assert create_resp.status_code == 201
    cid = UUID(create_resp.json()["conversation"]["id"])

    # Alice sends a message so Bob has unread_count == 1
    m1_resp = await client.post(
        f"/api/v1/conversations/{cid}/messages",
        headers=_auth(alice_tok),
        json={"body": "unread before departure"},
    )
    assert m1_resp.status_code == 201
    m1_seq = int(m1_resp.json()["seq"])

    now = datetime.now(UTC)
    await db_session.execute(
        text(
            """
            UPDATE conversation_members
            SET status = 'left',
                role = 'member',
                left_at = :left_at,
                departed_group_name_snapshot = 'Original Frozen Name',
                departed_last_activity_at = :left_at
            WHERE conversation_id = :cid AND user_id = :uid
            """
        ),
        {"cid": cid, "uid": bob_id, "left_at": now},
    )
    await db_session.execute(
        text(
            """
            UPDATE group_membership_intervals
            SET end_seq = :end_seq, end_at = :left_at
            WHERE conversation_id = :cid AND user_id = :uid AND end_seq IS NULL
            """
        ),
        {"cid": cid, "uid": bob_id, "end_seq": m1_seq, "left_at": now},
    )
    await db_session.commit()

    # Alice renames the group & changes description after Bob's departure
    upd_resp = await client.patch(
        f"/api/v1/conversations/{cid}/group",
        headers=_auth(alice_tok),
        json={"name": "Renamed After Departure", "description": "New Secret Desc"},
    )
    assert upd_resp.status_code == 200

    # Bob's sidebar & detail show frozen name, description=None, active_member_count=None,
    # viewer_role=None, can_modify_messages=False, membership_status='left', unread_count=1
    conv_repo = ConversationsRepository(db_session)
    bob_summary = await conv_repo.get_conversation_for_member(conversation_id=cid, user_id=bob_id)
    assert bob_summary is not None
    assert bob_summary.title == "Original Frozen Name"
    assert bob_summary.group_description is None
    assert bob_summary.active_member_count is None
    assert bob_summary.viewer_role is None
    assert bob_summary.can_modify_messages is False
    assert bob_summary.membership_status == "left"
    assert bob_summary.unread_count == 1

    # REST API also exposes membership_status
    list_resp = await client.get("/api/v1/conversations?filter=groups", headers=_auth(bob_tok))
    assert list_resp.status_code == 200
    items = list_resp.json()["items"]
    assert len(items) == 1
    assert items[0]["membership_status"] == "left"
    assert items[0]["title"] == "Original Frozen Name"
    assert items[0]["group_description"] is None
    assert items[0]["active_member_count"] is None
    assert items[0]["viewer_role"] is None
    assert items[0]["can_modify_messages"] is False
    assert items[0]["unread_count"] == 1

    # Combined search matches frozen name, NOT post-departure renamed name
    frozen_q = normalize_directory_query("Original Frozen")
    assert frozen_q is not None
    frozen_search = await conv_repo.search_combined(user_id=bob_id, normalized=frozen_q)
    assert len(frozen_search.conversations) == 1
    renamed_q = normalize_directory_query("Renamed After")
    assert renamed_q is not None
    renamed_search = await conv_repo.search_combined(user_id=bob_id, normalized=renamed_q)
    assert len(renamed_search.conversations) == 0

    # Mark sidebar_removed_at -> conversation returns 404
    await db_session.execute(
        text(
            """
            UPDATE conversation_members
            SET sidebar_removed_at = :ts, is_hidden = TRUE
            WHERE conversation_id = :cid AND user_id = :uid
            """
        ),
        {"cid": cid, "uid": bob_id, "ts": now + timedelta(seconds=1)},
    )
    await db_session.commit()
    get_removed = await client.get(f"/api/v1/conversations/{cid}", headers=_auth(bob_tok))
    assert get_removed.status_code == 404
