from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_realtime_broker
from app.core.rate_limit import (
    GROUP_LEAVE_USER_RULE,
    GROUP_MEMBER_REMOVE_USER_RULE,
    GROUP_MEMBER_ROLE_USER_RULE,
    GROUP_SIDEBAR_REMOVE_USER_RULE,
)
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


class _SpyRealtimeBroker:
    def __init__(self) -> None:
        self.events: list[tuple[UUID, dict[str, Any]]] = []

    async def publish_to_user(self, user_id: UUID, event: dict[str, Any]) -> int:
        self.events.append((user_id, event))
        return 1

    def is_user_online(self, user_id: UUID) -> bool:
        return False

    def clear(self) -> None:
        self.events.clear()


@pytest.mark.asyncio
async def test_remove_group_member_admin_removes_regular_and_another_admin_and_ws_scoping(
    app: FastAPI,
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    spy = _SpyRealtimeBroker()
    app.dependency_overrides[get_realtime_broker] = lambda: spy
    try:
        alice_id, alice_tok = await _register_and_login(
            client, email="rm_alice@example.com", username="rm_alice", display_name="Alice"
        )
        bob_id, bob_tok = await _register_and_login(
            client, email="rm_bob@example.com", username="rm_bob", display_name="Bob"
        )
        carol_id, carol_tok = await _register_and_login(
            client, email="rm_carol@example.com", username="rm_carol", display_name="Carol"
        )
        create_resp = await client.post(
            "/api/v1/conversations/groups",
            headers=_auth(alice_tok),
            json={
                "name": "Gov Removal Group",
                "description": "Team chat",
                "member_ids": [str(bob_id), str(carol_id)],
            },
        )
        assert create_resp.status_code == 201, create_resp.text
        cid = UUID(create_resp.json()["conversation"]["id"])

        # Promote Bob to admin directly in DB (PATCH .../role is implemented in Phase 5)
        await db_session.execute(
            text(
                "UPDATE conversation_members SET role = 'admin' "
                "WHERE conversation_id = :cid AND user_id = :uid"
            ),
            {"cid": cid, "uid": bob_id},
        )
        await db_session.commit()

        # Alice sends a message so Bob & Carol have unread_count == 1
        msg_resp = await client.post(
            f"/api/v1/conversations/{cid}/messages",
            headers=_auth(alice_tok),
            json={"body": "hello before removal"},
        )
        assert msg_resp.status_code == 201, msg_resp.text
        spy.clear()

        # Admin Alice removes Regular Member Carol
        rm_carol = await client.delete(
            f"/api/v1/conversations/{cid}/members/{carol_id}",
            headers=_auth(alice_tok),
        )
        assert rm_carol.status_code == 200, rm_carol.text
        body = rm_carol.json()
        assert body["removed_user_id"] == str(carol_id)
        assert body["group"]["active_member_count"] == 2
        assert body["group"]["viewer_role"] == "admin"
        assert {m["id"] for m in body["group"]["members"]} == {str(alice_id), str(bob_id)}
        notice = body["system_notice"]
        assert notice["kind"] == "system_notice"
        assert notice["system_notice_type"] == "member_removed"
        assert notice["sender_id"] == str(alice_id)
        assert notice["body"] == "Alice removed Carol"
        notice_seq = int(notice["seq"])

        # DB state: Carol's interval closed at notice_seq + frozen snapshot persisted
        carol_cm = (
            await db_session.execute(
                text(
                    "SELECT status, role, left_at, departed_group_name_snapshot, "
                    "departed_last_activity_at "
                    "FROM conversation_members "
                    "WHERE conversation_id = :cid AND user_id = :uid"
                ),
                {"cid": cid, "uid": carol_id},
            )
        ).one()
        assert carol_cm.status == "removed"
        assert carol_cm.role == "member"
        assert carol_cm.left_at is not None
        assert carol_cm.departed_group_name_snapshot == "Gov Removal Group"
        assert carol_cm.departed_last_activity_at is not None

        carol_iv = (
            await db_session.execute(
                text(
                    "SELECT end_seq, end_at, is_discarded "
                    "FROM group_membership_intervals "
                    "WHERE conversation_id = :cid AND user_id = :uid"
                ),
                {"cid": cid, "uid": carol_id},
            )
        ).one()
        assert carol_iv.end_seq == notice_seq
        assert carol_iv.end_at is not None
        assert carol_iv.is_discarded is False

        # System notice did NOT increment unread_count for active Bob or departed Carol
        bob_conv = await client.get(f"/api/v1/conversations/{cid}", headers=_auth(bob_tok))
        assert bob_conv.status_code == 200
        assert bob_conv.json()["unread_count"] == 1
        assert bob_conv.json()["last_message_preview"] == "Alice removed Carol"
        assert bob_conv.json()["last_message_kind"] == "system_notice"
        assert bob_conv.json()["active_member_count"] == 2
        assert bob_conv.json()["membership_status"] == "active"

        carol_conv = await client.get(f"/api/v1/conversations/{cid}", headers=_auth(carol_tok))
        assert carol_conv.status_code == 200
        assert carol_conv.json()["unread_count"] == 1
        assert carol_conv.json()["title"] == "Gov Removal Group"
        assert carol_conv.json()["group_description"] is None
        assert carol_conv.json()["active_member_count"] is None
        assert carol_conv.json()["viewer_role"] is None
        assert carol_conv.json()["can_modify_messages"] is False
        assert carol_conv.json()["membership_status"] == "removed"

        # WS event scoping: active Alice & Bob get read_only_for_viewer=False,
        # removed Carol gets read_only_for_viewer=True & membership_status='removed'
        events_by_user = {uid: ev for uid, ev in spy.events}
        assert set(events_by_user.keys()) == {alice_id, bob_id, carol_id}
        for active_uid in (alice_id, bob_id):
            ev = events_by_user[active_uid]
            assert ev["type"] == "group_updated"
            payload = ev["payload"]
            assert payload["action"] == "member_removed"
            assert payload["read_only_for_viewer"] is False
            assert payload["active_member_count"] == 2
            assert payload["viewer_role"] == "admin"
            assert payload["membership_status"] == "active"
            assert payload["affected_user_ids"] == [str(carol_id)]
            assert payload["system_notice"]["body"] == "Alice removed Carol"

        carol_ev = events_by_user[carol_id]
        assert carol_ev["type"] == "group_updated"
        carol_payload = carol_ev["payload"]
        assert carol_payload["action"] == "member_removed"
        assert carol_payload["read_only_for_viewer"] is True
        assert carol_payload["active_member_count"] is None
        assert carol_payload["viewer_role"] is None
        assert carol_payload["membership_status"] == "removed"
        assert carol_payload["group_name"] == "Gov Removal Group"
        assert carol_payload["group_description"] is None

        # Zero post-removal WS updates to Carol when Alice sends a message or removes Bob
        spy.clear()
        post_msg = await client.post(
            f"/api/v1/conversations/{cid}/messages",
            headers=_auth(alice_tok),
            json={"body": "after carol left"},
        )
        assert post_msg.status_code == 201
        assert all(uid != carol_id for uid, _ in spy.events)

        # Admin Alice removes Admin Bob -> valid open 1-member group with Alice as sole Admin
        spy.clear()
        rm_bob = await client.delete(
            f"/api/v1/conversations/{cid}/members/{bob_id}",
            headers=_auth(alice_tok),
        )
        assert rm_bob.status_code == 200, rm_bob.text
        bob_body = rm_bob.json()
        assert bob_body["removed_user_id"] == str(bob_id)
        assert bob_body["group"]["active_member_count"] == 1
        assert bob_body["group"]["viewer_role"] == "admin"
        assert [m["id"] for m in bob_body["group"]["members"]] == [str(alice_id)]
        assert bob_body["system_notice"]["body"] == "Alice removed Bob"
        assert all(uid != carol_id for uid, _ in spy.events)

        # Sole remaining Admin Alice can still send messages in the open 1-member group
        solo_msg = await client.post(
            f"/api/v1/conversations/{cid}/messages",
            headers=_auth(alice_tok),
            json={"body": "still open with 1 member"},
        )
        assert solo_msg.status_code == 201
    finally:
        app.dependency_overrides.pop(get_realtime_broker, None)


@pytest.mark.asyncio
async def test_remove_group_member_authorization_errors_and_rate_limit(
    client: AsyncClient,
    rate_limiter: Any,
) -> None:
    alice_id, alice_tok = await _register_and_login(
        client, email="rm_err_alice@example.com", username="rm_err_alice", display_name="Alice"
    )
    bob_id, bob_tok = await _register_and_login(
        client, email="rm_err_bob@example.com", username="rm_err_bob", display_name="Bob"
    )
    carol_id, carol_tok = await _register_and_login(
        client, email="rm_err_carol@example.com", username="rm_err_carol", display_name="Carol"
    )
    outsider_id, outsider_tok = await _register_and_login(
        client, email="rm_err_out@example.com", username="rm_err_out", display_name="Outsider"
    )
    create_resp = await client.post(
        "/api/v1/conversations/groups",
        headers=_auth(alice_tok),
        json={"name": "Auth Check Group", "member_ids": [str(bob_id), str(carol_id)]},
    )
    assert create_resp.status_code == 201
    cid = UUID(create_resp.json()["conversation"]["id"])

    dm_resp = await client.post(
        "/api/v1/conversations/dm",
        headers=_auth(alice_tok),
        json={"recipient_id": str(outsider_id)},
    )
    assert dm_resp.status_code in (200, 201)
    dm_id = UUID(dm_resp.json()["conversation"]["id"])

    # 401 unauthenticated
    unauth = await client.delete(f"/api/v1/conversations/{cid}/members/{carol_id}")
    assert unauth.status_code == 401

    # 403 group_admin_required for Regular Member Bob
    bob_attempt = await client.delete(
        f"/api/v1/conversations/{cid}/members/{carol_id}",
        headers=_auth(bob_tok),
    )
    assert bob_attempt.status_code == 403
    assert bob_attempt.json()["error"]["code"] == "group_admin_required"

    # 400 group_self_remove_not_allowed for Admin Alice targeting herself
    self_attempt = await client.delete(
        f"/api/v1/conversations/{cid}/members/{alice_id}",
        headers=_auth(alice_tok),
    )
    assert self_attempt.status_code == 400
    assert self_attempt.json()["error"]["code"] == "group_self_remove_not_allowed"

    # 404 conversation_unavailable for outsider and DM
    out_attempt = await client.delete(
        f"/api/v1/conversations/{cid}/members/{carol_id}",
        headers=_auth(outsider_tok),
    )
    assert out_attempt.status_code == 404
    assert out_attempt.json()["error"]["code"] == "conversation_unavailable"

    dm_attempt = await client.delete(
        f"/api/v1/conversations/{dm_id}/members/{outsider_id}",
        headers=_auth(alice_tok),
    )
    assert dm_attempt.status_code == 404
    assert dm_attempt.json()["error"]["code"] == "conversation_unavailable"

    # 409 group_member_not_active for outsider target
    non_member_target = await client.delete(
        f"/api/v1/conversations/{cid}/members/{outsider_id}",
        headers=_auth(alice_tok),
    )
    assert non_member_target.status_code == 409
    assert non_member_target.json()["error"]["code"] == "group_member_not_active"

    # Remove Carol, then confirm 409 for already-removed target and 404 for departed caller
    ok_rm = await client.delete(
        f"/api/v1/conversations/{cid}/members/{carol_id}",
        headers=_auth(alice_tok),
    )
    assert ok_rm.status_code == 200

    dup_rm = await client.delete(
        f"/api/v1/conversations/{cid}/members/{carol_id}",
        headers=_auth(alice_tok),
    )
    assert dup_rm.status_code == 409
    assert dup_rm.json()["error"]["code"] == "group_member_not_active"

    dep_caller = await client.delete(
        f"/api/v1/conversations/{cid}/members/{bob_id}",
        headers=_auth(carol_tok),
    )
    assert dep_caller.status_code == 404
    assert dep_caller.json()["error"]["code"] == "conversation_unavailable"

    # Exhaust GROUP_MEMBER_REMOVE_USER_RULE (20/60s) -> 429 rate_limited
    rate_limiter.reset_all()
    for _ in range(GROUP_MEMBER_REMOVE_USER_RULE.max_attempts):
        resp = await client.delete(
            f"/api/v1/conversations/{cid}/members/{outsider_id}",
            headers=_auth(alice_tok),
        )
        assert resp.status_code == 409
    throttled = await client.delete(
        f"/api/v1/conversations/{cid}/members/{outsider_id}",
        headers=_auth(alice_tok),
    )
    assert throttled.status_code == 429
    assert throttled.json()["error"]["code"] == "rate_limited"
    assert "retry-after" in {k.lower() for k in throttled.headers}


@pytest.mark.asyncio
async def test_leave_group_regular_member_closes_interval_and_scopes_ws(
    client: AsyncClient,
    db_session: AsyncSession,
    app: FastAPI,
) -> None:
    spy = _SpyRealtimeBroker()
    app.dependency_overrides[get_realtime_broker] = lambda: spy
    try:
        alice_id, alice_tok = await _register_and_login(
            client, email="l_reg_alice@example.com", username="l_reg_alice", display_name="Alice"
        )
        bob_id, bob_tok = await _register_and_login(
            client, email="l_reg_bob@example.com", username="l_reg_bob", display_name="Bob"
        )
        carol_id, carol_tok = await _register_and_login(
            client, email="l_reg_carol@example.com", username="l_reg_carol", display_name="Carol"
        )

        create_resp = await client.post(
            "/api/v1/conversations/groups",
            headers=_auth(alice_tok),
            json={
                "name": "Alpha Crew",
                "description": "Private team desc",
                "member_ids": [str(bob_id), str(carol_id)],
            },
        )
        assert create_resp.status_code == 201, create_resp.text
        cid = create_resp.json()["conversation"]["id"]

        # Send one message from Alice so Bob has unread_count=1 before leaving
        msg_resp = await client.post(
            f"/api/v1/conversations/{cid}/messages",
            headers=_auth(alice_tok),
            json={"body": "Pre-leave ping"},
        )
        assert msg_resp.status_code == 201, msg_resp.text

        spy.clear()

        leave_resp = await client.post(
            f"/api/v1/conversations/{cid}/leave",
            headers=_auth(bob_tok),
        )
        assert leave_resp.status_code == 200, leave_resp.text
        data = leave_resp.json()

        conv = data["conversation"]
        assert conv["id"] == cid
        assert conv["title"] == "Alpha Crew"
        assert conv["group_description"] is None
        assert conv["active_member_count"] is None
        assert conv["viewer_role"] is None
        assert conv["membership_status"] == "left"
        assert conv["can_modify_messages"] is False
        assert conv["unread_count"] == 1
        assert conv["last_message_preview"] == "Bob left"
        assert conv["last_message_kind"] == "system_notice"

        notice = data["system_notice"]
        assert notice["kind"] == "system_notice"
        assert notice["system_notice_type"] == "member_left"
        assert notice["sender_id"] == str(bob_id)
        assert notice["body"] == "Bob left"
        left_seq = int(notice["seq"])

        # DB interval closed + frozen snapshot
        iv_row = (
            await db_session.execute(
                text(
                    """
                    SELECT end_seq, end_at, is_discarded
                    FROM group_membership_intervals
                    WHERE conversation_id = :cid AND user_id = :uid
                    """
                ),
                {"cid": UUID(cid), "uid": bob_id},
            )
        ).one()
        assert iv_row.end_seq == left_seq
        assert iv_row.end_at is not None
        assert iv_row.is_discarded is False

        cm_row = (
            await db_session.execute(
                text(
                    """
                    SELECT status, role, departed_group_name_snapshot, departed_last_activity_at
                    FROM conversation_members
                    WHERE conversation_id = :cid AND user_id = :uid
                    """
                ),
                {"cid": UUID(cid), "uid": bob_id},
            )
        ).one()
        assert cm_row.status == "left"
        assert cm_row.role == "member"
        assert cm_row.departed_group_name_snapshot == "Alpha Crew"
        assert cm_row.departed_last_activity_at is not None

        # WS scoping: Alice & Carol get active member_left; Bob gets read_only_for_viewer=True
        alice_events = [e for uid, e in spy.events if uid == alice_id]
        carol_events = [e for uid, e in spy.events if uid == carol_id]
        bob_events = [e for uid, e in spy.events if uid == bob_id]
        assert len(alice_events) == 1
        assert alice_events[0]["type"] == "group_updated"
        assert alice_events[0]["payload"]["action"] == "member_left"
        assert alice_events[0]["payload"]["read_only_for_viewer"] is False
        assert alice_events[0]["payload"]["active_member_count"] == 2
        assert alice_events[0]["payload"]["viewer_role"] == "admin"
        assert alice_events[0]["payload"]["membership_status"] == "active"

        assert len(carol_events) == 1
        assert carol_events[0]["payload"]["viewer_role"] == "member"
        assert carol_events[0]["payload"]["active_member_count"] == 2

        assert len(bob_events) == 1
        assert bob_events[0]["type"] == "group_updated"
        assert bob_events[0]["payload"]["action"] == "member_left"
        assert bob_events[0]["payload"]["read_only_for_viewer"] is True
        assert bob_events[0]["payload"]["active_member_count"] is None
        assert bob_events[0]["payload"]["viewer_role"] is None
        assert bob_events[0]["payload"]["membership_status"] == "left"
        assert bob_events[0]["payload"]["group_description"] is None

        # Post-departure messages never reach Bob
        spy.clear()
        post_msg = await client.post(
            f"/api/v1/conversations/{cid}/messages",
            headers=_auth(alice_tok),
            json={"body": "Secret after Bob left"},
        )
        assert post_msg.status_code == 201
        bob_post_events = [e for uid, e in spy.events if uid == bob_id]
        assert bob_post_events == []

        # Carol's feed shows Bob left; Bob's feed ends at Bob left
        carol_feed = await client.get(
            f"/api/v1/conversations/{cid}/messages", headers=_auth(carol_tok)
        )
        assert carol_feed.status_code == 200
        assert any(m["body"] == "Secret after Bob left" for m in carol_feed.json()["items"])

        bob_feed = await client.get(f"/api/v1/conversations/{cid}/messages", headers=_auth(bob_tok))
        assert bob_feed.status_code == 200
        bob_bodies = [m["body"] for m in bob_feed.json()["items"]]
        assert "Bob left" in bob_bodies
        assert "Secret after Bob left" not in bob_bodies
    finally:
        app.dependency_overrides.pop(get_realtime_broker, None)


@pytest.mark.asyncio
async def test_leave_group_sole_admin_auto_promotion_tie_breaker_and_isolation(
    client: AsyncClient,
    db_session: AsyncSession,
    app: FastAPI,
) -> None:
    spy = _SpyRealtimeBroker()
    app.dependency_overrides[get_realtime_broker] = lambda: spy
    try:
        admin_id, admin_tok = await _register_and_login(
            client, email="l_suc_admin@example.com", username="l_suc_admin", display_name="Alice"
        )
        bob_id, bob_tok = await _register_and_login(
            client, email="l_suc_bob@example.com", username="l_suc_bob", display_name="Bob"
        )
        carol_id, carol_tok = await _register_and_login(
            client, email="l_suc_carol@example.com", username="l_suc_carol", display_name="Carol"
        )

        # Case A: Same-batch joined_at tie-breaker uses joined_order_seq (Carol < Bob)
        tie_resp = await client.post(
            "/api/v1/conversations/groups",
            headers=_auth(admin_tok),
            json={"name": "Tie Breaker", "member_ids": [str(bob_id), str(carol_id)]},
        )
        assert tie_resp.status_code == 201, tie_resp.text
        tie_cid = tie_resp.json()["conversation"]["id"]
        same_ts = datetime.now(UTC) - timedelta(hours=2)
        await db_session.execute(
            text(
                """
                UPDATE conversation_members
                SET joined_at = :ts,
                    joined_order_seq = CASE WHEN user_id = :carol_id THEN 10 ELSE 20 END
                WHERE conversation_id = :cid AND user_id IN (:bob_id, :carol_id)
                """
            ),
            {"ts": same_ts, "cid": UUID(tie_cid), "bob_id": bob_id, "carol_id": carol_id},
        )
        await db_session.commit()
        spy.clear()
        tie_leave = await client.post(
            f"/api/v1/conversations/{tie_cid}/leave", headers=_auth(admin_tok)
        )
        assert tie_leave.status_code == 200, tie_leave.text
        tie_carol_events = [e for uid, e in spy.events if uid == carol_id]
        assert [e["payload"]["action"] for e in tie_carol_events] == [
            "member_left",
            "role_promoted",
        ]
        assert tie_carol_events[1]["payload"]["viewer_role"] == "admin"
        assert tie_carol_events[1]["payload"]["system_notice"]["body"] == "Carol became Admin"

        # Case B: Re-added member uses current-membership seniority
        create_resp = await client.post(
            "/api/v1/conversations/groups",
            headers=_auth(admin_tok),
            json={"name": "Succession Lab", "member_ids": [str(bob_id), str(carol_id)]},
        )
        assert create_resp.status_code == 201, create_resp.text
        cid = create_resp.json()["conversation"]["id"]

        # Force identical joined_at for Bob and Carol, with Bob having lower joined_order_seq
        await db_session.execute(
            text(
                """
                UPDATE conversation_members
                SET joined_at = :ts,
                    joined_order_seq = CASE WHEN user_id = :bob_id THEN 30 ELSE 40 END
                WHERE conversation_id = :cid AND user_id IN (:bob_id, :carol_id)
                """
            ),
            {"ts": same_ts, "cid": UUID(cid), "bob_id": bob_id, "carol_id": carol_id},
        )
        await db_session.commit()

        # Bob leaves and gets re-added -> Carol now has older current-membership seniority
        assert (
            await client.post(f"/api/v1/conversations/{cid}/leave", headers=_auth(bob_tok))
        ).status_code == 200
        readd_resp = await client.post(
            f"/api/v1/conversations/{cid}/members",
            headers=_auth(admin_tok),
            json={"user_ids": [str(bob_id)]},
        )
        assert readd_resp.status_code == 200, readd_resp.text

        spy.clear()

        # Sole Admin Alice leaves -> Carol MUST become Admin (not re-added Bob)
        leave_resp = await client.post(
            f"/api/v1/conversations/{cid}/leave",
            headers=_auth(admin_tok),
        )
        assert leave_resp.status_code == 200, leave_resp.text
        leave_data = leave_resp.json()
        assert leave_data["system_notice"]["system_notice_type"] == "member_left"
        assert leave_data["system_notice"]["body"] == "Alice left"
        assert "became Admin" not in leave_data["conversation"]["last_message_preview"]

        # Leaver WS stream MUST exclude promotion event/notice
        alice_events = [e for uid, e in spy.events if uid == admin_id]
        assert len(alice_events) == 1
        assert alice_events[0]["payload"]["action"] == "member_left"
        assert alice_events[0]["payload"]["read_only_for_viewer"] is True

        # Remaining active members receive member_left then role_promoted in order
        carol_events = [e for uid, e in spy.events if uid == carol_id]
        assert [e["payload"]["action"] for e in carol_events] == ["member_left", "role_promoted"]
        assert carol_events[0]["payload"]["viewer_role"] == "member"
        assert carol_events[1]["payload"]["viewer_role"] == "admin"
        assert (
            carol_events[1]["payload"]["system_notice"]["system_notice_type"] == "member_promoted"
        )
        assert carol_events[1]["payload"]["system_notice"]["body"] == "Carol became Admin"
        assert carol_events[1]["payload"]["active_member_count"] == 2

        bob_events = [e for uid, e in spy.events if uid == bob_id]
        assert [e["payload"]["action"] for e in bob_events] == ["member_left", "role_promoted"]
        assert bob_events[1]["payload"]["viewer_role"] == "member"

        # Leaver history excludes promotion notice (end_seq = left_notice_seq < promo_seq)
        alice_feed = await client.get(
            f"/api/v1/conversations/{cid}/messages", headers=_auth(admin_tok)
        )
        assert alice_feed.status_code == 200
        alice_bodies = [m["body"] for m in alice_feed.json()["items"]]
        assert "Alice left" in alice_bodies
        assert "Carol became Admin" not in alice_bodies

        # Carol immediately has Admin access via GET .../group
        carol_detail = await client.get(
            f"/api/v1/conversations/{cid}/group", headers=_auth(carol_tok)
        )
        assert carol_detail.status_code == 200
        assert carol_detail.json()["viewer_role"] == "admin"

        # Now Carol leaves 2->1 -> Bob automatically becomes sole Admin of open 1-member group
        spy.clear()
        c_leave = await client.post(f"/api/v1/conversations/{cid}/leave", headers=_auth(carol_tok))
        assert c_leave.status_code == 200
        bob_detail = await client.get(f"/api/v1/conversations/{cid}/group", headers=_auth(bob_tok))
        assert bob_detail.status_code == 200
        assert bob_detail.json()["viewer_role"] == "admin"
        assert bob_detail.json()["active_member_count"] == 1

        # Now Bob leaves 1->0 -> clean exit with zero promotion notices after leaving
        spy.clear()
        b_leave = await client.post(f"/api/v1/conversations/{cid}/leave", headers=_auth(bob_tok))
        assert b_leave.status_code == 200
        b_left_seq = int(b_leave.json()["system_notice"]["seq"])
        promo_after_zero_count = (
            await db_session.execute(
                text(
                    """
                    SELECT COUNT(*)::int
                    FROM messages
                    WHERE conversation_id = :cid
                      AND system_notice_type = 'member_promoted'
                      AND seq > :b_left_seq
                    """
                ),
                {"cid": UUID(cid), "b_left_seq": b_left_seq},
            )
        ).scalar_one()
        assert promo_after_zero_count == 0
    finally:
        app.dependency_overrides.pop(get_realtime_broker, None)


@pytest.mark.asyncio
async def test_leave_group_multi_admin_no_transfer_and_error_paths(
    client: AsyncClient,
    db_session: AsyncSession,
    app: FastAPI,
    rate_limiter: Any,
) -> None:
    spy = _SpyRealtimeBroker()
    app.dependency_overrides[get_realtime_broker] = lambda: spy
    try:
        alice_id, alice_tok = await _register_and_login(
            client, email="l_err_alice@example.com", username="l_err_alice", display_name="Alice"
        )
        bob_id, _ = await _register_and_login(
            client, email="l_err_bob@example.com", username="l_err_bob", display_name="Bob"
        )
        outsider_id, outsider_tok = await _register_and_login(
            client, email="l_err_out@example.com", username="l_err_out", display_name="Out"
        )

        create_resp = await client.post(
            "/api/v1/conversations/groups",
            headers=_auth(alice_tok),
            json={"name": "Multi Admin", "member_ids": [str(bob_id)]},
        )
        assert create_resp.status_code == 201
        cid = create_resp.json()["conversation"]["id"]

        # Promote Bob directly in DB to simulate coexisting Admins before US3 API exists
        await db_session.execute(
            text(
                "UPDATE conversation_members SET role = 'admin' "
                "WHERE conversation_id = :cid AND user_id = :bob_id"
            ),
            {"cid": UUID(cid), "bob_id": bob_id},
        )
        await db_session.commit()

        # Open a DM for 404 verification
        dm_resp = await client.post(
            "/api/v1/conversations/dm",
            headers=_auth(alice_tok),
            json={"recipient_id": str(outsider_id)},
        )
        assert dm_resp.status_code in (200, 201)
        dm_id = dm_resp.json()["conversation"]["id"]

        # 401 unauthenticated
        assert (await client.post(f"/api/v1/conversations/{cid}/leave")).status_code == 401

        # 404 outsider and DM
        out_leave = await client.post(
            f"/api/v1/conversations/{cid}/leave", headers=_auth(outsider_tok)
        )
        assert out_leave.status_code == 404
        assert out_leave.json()["error"]["code"] == "conversation_unavailable"

        dm_leave = await client.post(
            f"/api/v1/conversations/{dm_id}/leave", headers=_auth(alice_tok)
        )
        assert dm_leave.status_code == 404
        assert dm_leave.json()["error"]["code"] == "conversation_unavailable"

        # Multi-admin leave performs zero automatic promotion
        spy.clear()
        ok_leave = await client.post(f"/api/v1/conversations/{cid}/leave", headers=_auth(alice_tok))
        assert ok_leave.status_code == 200
        bob_events = [e for uid, e in spy.events if uid == bob_id]
        assert [e["payload"]["action"] for e in bob_events] == ["member_left"]
        assert bob_events[0]["payload"]["viewer_role"] == "admin"

        # 409 group_member_not_active on stale double-leave
        dup_leave = await client.post(
            f"/api/v1/conversations/{cid}/leave", headers=_auth(alice_tok)
        )
        assert dup_leave.status_code == 409
        assert dup_leave.json()["error"]["code"] == "group_member_not_active"

        # 404 after sidebar_removed_at is set
        await db_session.execute(
            text(
                "UPDATE conversation_members "
                "SET sidebar_removed_at = GREATEST(NOW(), left_at), is_hidden = TRUE "
                "WHERE conversation_id = :cid AND user_id = :alice_id"
            ),
            {"cid": UUID(cid), "alice_id": alice_id},
        )
        await db_session.commit()
        removed_leave = await client.post(
            f"/api/v1/conversations/{cid}/leave", headers=_auth(alice_tok)
        )
        assert removed_leave.status_code == 404
        assert removed_leave.json()["error"]["code"] == "conversation_unavailable"

        # Exhaust GROUP_LEAVE_USER_RULE (15/60s) -> 429 rate_limited
        rate_limiter.reset_all()
        for _ in range(GROUP_LEAVE_USER_RULE.max_attempts):
            resp = await client.post(
                f"/api/v1/conversations/{cid}/leave", headers=_auth(outsider_tok)
            )
            assert resp.status_code == 404
        throttled = await client.post(
            f"/api/v1/conversations/{cid}/leave", headers=_auth(outsider_tok)
        )
        assert throttled.status_code == 429
        assert throttled.json()["error"]["code"] == "rate_limited"
        assert "retry-after" in {k.lower() for k in throttled.headers}
    finally:
        app.dependency_overrides.pop(get_realtime_broker, None)


# =========================================================================
# US3 (US-19): Promote and demote group Admins
# =========================================================================


@pytest.mark.asyncio
async def test_update_member_role_promote_demote_self_demote_and_idempotency(
    client: AsyncClient,
    db_session: AsyncSession,
    app: FastAPI,
) -> None:
    spy = _SpyRealtimeBroker()
    app.dependency_overrides[get_realtime_broker] = lambda: spy
    try:
        alice_id, alice_tok = await _register_and_login(
            client, email="role_alice@example.com", username="role_alice", display_name="Alice"
        )
        bob_id, bob_tok = await _register_and_login(
            client, email="role_bob@example.com", username="role_bob", display_name="Bob"
        )
        carol_id, carol_tok = await _register_and_login(
            client, email="role_carol@example.com", username="role_carol", display_name="Carol"
        )
        dave_id, dave_tok = await _register_and_login(
            client, email="role_dave@example.com", username="role_dave", display_name="Dave"
        )

        create_resp = await client.post(
            "/api/v1/conversations/groups",
            headers=_auth(alice_tok),
            json={
                "name": "Role Lab",
                "member_ids": [str(bob_id), str(carol_id), str(dave_id)],
            },
        )
        assert create_resp.status_code == 201, create_resp.text
        cid = create_resp.json()["conversation"]["id"]

        # Dave leaves early so we verify departed members receive 0 WS role events
        assert (
            await client.post(f"/api/v1/conversations/{cid}/leave", headers=_auth(dave_tok))
        ).status_code == 200

        # Sole Admin Alice cannot step down (409 group_last_admin_cannot_demote)
        spy.clear()
        sole_resp = await client.patch(
            f"/api/v1/conversations/{cid}/members/{alice_id}/role",
            headers=_auth(alice_tok),
            json={"role": "member"},
        )
        assert sole_resp.status_code == 409, sole_resp.text
        assert sole_resp.json()["error"]["code"] == "group_last_admin_cannot_demote"
        assert spy.events == []

        # Promote Bob -> Admin (coexisting Admins + member_promoted notice + live WS)
        spy.clear()
        promo_resp = await client.patch(
            f"/api/v1/conversations/{cid}/members/{bob_id}/role",
            headers=_auth(alice_tok),
            json={"role": "admin"},
        )
        assert promo_resp.status_code == 200, promo_resp.text
        promo_data = promo_resp.json()
        assert promo_data["changed"] is True
        assert promo_data["member"]["id"] == str(bob_id)
        assert promo_data["member"]["role"] == "admin"
        assert promo_data["group"]["viewer_role"] == "admin"
        assert promo_data["group"]["active_member_count"] == 3
        assert promo_data["system_notice"]["system_notice_type"] == "member_promoted"
        assert promo_data["system_notice"]["body"] == "Alice promoted Bob to Admin"

        # WS broadcast strictly to active members (Alice, Bob, Carol), 0 to departed Dave
        assert {uid for uid, _ in spy.events} == {alice_id, bob_id, carol_id}
        bob_event = next(e for uid, e in spy.events if uid == bob_id)
        assert bob_event["type"] == "group_updated"
        assert bob_event["payload"]["action"] == "role_promoted"
        assert bob_event["payload"]["viewer_role"] == "admin"
        assert bob_event["payload"]["membership_status"] == "active"
        assert bob_event["payload"]["read_only_for_viewer"] is False
        assert bob_event["payload"]["active_member_count"] == 3
        assert bob_event["payload"]["affected_user_ids"] == [str(bob_id)]

        # Idempotent same-role promote returns 200 changed=False with zero duplicate notices
        spy.clear()
        idem_resp = await client.patch(
            f"/api/v1/conversations/{cid}/members/{bob_id}/role",
            headers=_auth(alice_tok),
            json={"role": "admin"},
        )
        assert idem_resp.status_code == 200, idem_resp.text
        idem_data = idem_resp.json()
        assert idem_data["changed"] is False
        assert idem_data["system_notice"] is None
        assert idem_data["member"]["role"] == "admin"
        assert spy.events == []

        # Bob (now co-Admin) promotes Carol -> Admin
        c_promo = await client.patch(
            f"/api/v1/conversations/{cid}/members/{carol_id}/role",
            headers=_auth(bob_tok),
            json={"role": "admin"},
        )
        assert c_promo.status_code == 200, c_promo.text
        assert c_promo.json()["system_notice"]["body"] == "Bob promoted Carol to Admin"

        # Alice demotes Carol -> Regular Member
        spy.clear()
        demote_resp = await client.patch(
            f"/api/v1/conversations/{cid}/members/{carol_id}/role",
            headers=_auth(alice_tok),
            json={"role": "member"},
        )
        assert demote_resp.status_code == 200, demote_resp.text
        demote_data = demote_resp.json()
        assert demote_data["changed"] is True
        assert demote_data["member"]["role"] == "member"
        assert demote_data["system_notice"]["system_notice_type"] == "member_demoted"
        assert demote_data["system_notice"]["body"] == "Alice removed Carol as Admin"
        carol_event = next(e for uid, e in spy.events if uid == carol_id)
        assert carol_event["payload"]["action"] == "role_demoted"
        assert carol_event["payload"]["viewer_role"] == "member"

        # Alice steps down as Admin (Bob is still Admin, so >= 2 Admins exist)
        spy.clear()
        step_resp = await client.patch(
            f"/api/v1/conversations/{cid}/members/{alice_id}/role",
            headers=_auth(alice_tok),
            json={"role": "member"},
        )
        assert step_resp.status_code == 200, step_resp.text
        step_data = step_resp.json()
        assert step_data["changed"] is True
        assert step_data["member"]["role"] == "member"
        assert step_data["group"]["viewer_role"] == "member"
        assert step_data["system_notice"]["system_notice_type"] == "member_demoted"
        assert step_data["system_notice"]["body"] == "Alice stepped down as Admin"
        alice_event = next(e for uid, e in spy.events if uid == alice_id)
        assert alice_event["payload"]["action"] == "role_demoted"
        assert alice_event["payload"]["viewer_role"] == "member"

        # Now Bob is sole Admin and cannot step down
        bob_sole = await client.patch(
            f"/api/v1/conversations/{cid}/members/{bob_id}/role",
            headers=_auth(bob_tok),
            json={"role": "member"},
        )
        assert bob_sole.status_code == 409
        assert bob_sole.json()["error"]["code"] == "group_last_admin_cannot_demote"

        # Carol (Regular Member) cannot promote anyone
        carol_forbid = await client.patch(
            f"/api/v1/conversations/{cid}/members/{alice_id}/role",
            headers=_auth(carol_tok),
            json={"role": "admin"},
        )
        assert carol_forbid.status_code == 403
        assert carol_forbid.json()["error"]["code"] == "group_admin_required"
    finally:
        app.dependency_overrides.pop(get_realtime_broker, None)


@pytest.mark.asyncio
async def test_update_member_role_authorization_validation_and_rate_limit(
    client: AsyncClient,
    rate_limiter: Any,
) -> None:
    alice_id, alice_tok = await _register_and_login(
        client, email="r_err_alice@example.com", username="r_err_alice", display_name="Alice"
    )
    bob_id, bob_tok = await _register_and_login(
        client, email="r_err_bob@example.com", username="r_err_bob", display_name="Bob"
    )
    outsider_id, outsider_tok = await _register_and_login(
        client, email="r_err_out@example.com", username="r_err_out", display_name="Out"
    )

    create_resp = await client.post(
        "/api/v1/conversations/groups",
        headers=_auth(alice_tok),
        json={"name": "Role Auth", "member_ids": [str(bob_id)]},
    )
    assert create_resp.status_code == 201
    cid = create_resp.json()["conversation"]["id"]

    dm_resp = await client.post(
        "/api/v1/conversations/dm",
        headers=_auth(alice_tok),
        json={"recipient_id": str(outsider_id)},
    )
    assert dm_resp.status_code in (200, 201)
    dm_id = dm_resp.json()["conversation"]["id"]

    # 401 unauthenticated
    assert (
        await client.patch(
            f"/api/v1/conversations/{cid}/members/{bob_id}/role",
            json={"role": "admin"},
        )
    ).status_code == 401

    # 422 invalid role
    bad_role = await client.patch(
        f"/api/v1/conversations/{cid}/members/{bob_id}/role",
        headers=_auth(alice_tok),
        json={"role": "owner"},
    )
    assert bad_role.status_code == 422

    # 403 group_admin_required for Regular Member
    reg_resp = await client.patch(
        f"/api/v1/conversations/{cid}/members/{bob_id}/role",
        headers=_auth(bob_tok),
        json={"role": "admin"},
    )
    assert reg_resp.status_code == 403
    assert reg_resp.json()["error"]["code"] == "group_admin_required"

    # 404 conversation_unavailable for outsider and DM
    out_resp = await client.patch(
        f"/api/v1/conversations/{cid}/members/{bob_id}/role",
        headers=_auth(outsider_tok),
        json={"role": "admin"},
    )
    assert out_resp.status_code == 404
    assert out_resp.json()["error"]["code"] == "conversation_unavailable"

    dm_role_resp = await client.patch(
        f"/api/v1/conversations/{dm_id}/members/{outsider_id}/role",
        headers=_auth(alice_tok),
        json={"role": "admin"},
    )
    assert dm_role_resp.status_code == 404
    assert dm_role_resp.json()["error"]["code"] == "conversation_unavailable"

    # Bob leaves -> 404 for departed caller, 409 group_member_not_active for departed target
    assert (
        await client.post(f"/api/v1/conversations/{cid}/leave", headers=_auth(bob_tok))
    ).status_code == 200

    dep_caller = await client.patch(
        f"/api/v1/conversations/{cid}/members/{alice_id}/role",
        headers=_auth(bob_tok),
        json={"role": "member"},
    )
    assert dep_caller.status_code == 404
    assert dep_caller.json()["error"]["code"] == "conversation_unavailable"

    dep_target = await client.patch(
        f"/api/v1/conversations/{cid}/members/{bob_id}/role",
        headers=_auth(alice_tok),
        json={"role": "admin"},
    )
    assert dep_target.status_code == 409
    assert dep_target.json()["error"]["code"] == "group_member_not_active"

    # Exhaust GROUP_MEMBER_ROLE_USER_RULE (20/60s) -> 429 rate_limited
    rate_limiter.reset_all()
    for _ in range(GROUP_MEMBER_ROLE_USER_RULE.max_attempts):
        resp = await client.patch(
            f"/api/v1/conversations/{cid}/members/{bob_id}/role",
            headers=_auth(outsider_tok),
            json={"role": "admin"},
        )
        assert resp.status_code == 404
    throttled = await client.patch(
        f"/api/v1/conversations/{cid}/members/{bob_id}/role",
        headers=_auth(outsider_tok),
        json={"role": "admin"},
    )
    assert throttled.status_code == 429
    assert throttled.json()["error"]["code"] == "rate_limited"
    assert "retry-after" in {k.lower() for k in throttled.headers}


# =========================================================================
# US4 (US-21): Departed read-only view, sidebar removal & re-addition
# =========================================================================


@pytest.mark.asyncio
async def test_departed_group_read_only_frozen_metadata_and_sidebar_removal(
    client: AsyncClient,
    db_session: AsyncSession,
    app: FastAPI,
    rate_limiter: Any,
) -> None:
    spy = _SpyRealtimeBroker()
    app.dependency_overrides[get_realtime_broker] = lambda: spy
    try:
        _alice_id, alice_tok = await _register_and_login(
            client, email="dep_alice@example.com", username="dep_alice", display_name="Alice"
        )
        bob_id, bob_tok = await _register_and_login(
            client, email="dep_bob@example.com", username="dep_bob", display_name="Bob"
        )
        _outsider_id, outsider_tok = await _register_and_login(
            client, email="dep_out@example.com", username="dep_out", display_name="Outsider"
        )

        create_resp = await client.post(
            "/api/v1/conversations/groups",
            headers=_auth(alice_tok),
            json={
                "name": "Original Group",
                "description": "Private description",
                "member_ids": [str(bob_id)],
            },
        )
        assert create_resp.status_code == 201, create_resp.text
        cid = create_resp.json()["conversation"]["id"]

        # Bob sends m1 (within 15 min window), Alice sends m2 (leaves unread for Bob)
        m1_resp = await client.post(
            f"/api/v1/conversations/{cid}/messages",
            headers=_auth(bob_tok),
            json={"body": "bob pre departure alpha"},
        )
        assert m1_resp.status_code == 201, m1_resp.text
        m1_id = m1_resp.json()["id"]

        m2_resp = await client.post(
            f"/api/v1/conversations/{cid}/messages",
            headers=_auth(alice_tok),
            json={"body": "alice unread pre departure beta"},
        )
        assert m2_resp.status_code == 201, m2_resp.text
        m2_seq = int(m2_resp.json()["seq"])

        # Active member cannot remove from sidebar (409 group_must_leave_before_removing)
        active_rm = await client.post(
            f"/api/v1/conversations/{cid}/remove-from-sidebar",
            headers=_auth(bob_tok),
        )
        assert active_rm.status_code == 409, active_rm.text
        assert active_rm.json()["error"]["code"] == "group_must_leave_before_removing"

        # Bob leaves while m2 is still unread
        leave_resp = await client.post(f"/api/v1/conversations/{cid}/leave", headers=_auth(bob_tok))
        assert leave_resp.status_code == 200, leave_resp.text
        left_data = leave_resp.json()
        assert left_data["conversation"]["membership_status"] == "left"
        assert left_data["conversation"]["unread_count"] == 1
        assert left_data["conversation"]["can_modify_messages"] is False
        assert left_data["conversation"]["group_description"] is None
        assert left_data["conversation"]["active_member_count"] is None
        assert left_data["conversation"]["viewer_role"] is None

        # Alice renames the group, updates description, and posts post-departure message m3
        rename_resp = await client.patch(
            f"/api/v1/conversations/{cid}/group",
            headers=_auth(alice_tok),
            json={"name": "Renamed Later", "description": "Secret new desc"},
        )
        assert rename_resp.status_code == 200, rename_resp.text

        m3_resp = await client.post(
            f"/api/v1/conversations/{cid}/messages",
            headers=_auth(alice_tok),
            json={"body": "alice post departure gamma"},
        )
        assert m3_resp.status_code == 201, m3_resp.text

        # Bob sees frozen name & null description on GET /conversations/{id} and /search
        detail_resp = await client.get(f"/api/v1/conversations/{cid}", headers=_auth(bob_tok))
        assert detail_resp.status_code == 200, detail_resp.text
        detail = detail_resp.json()
        assert detail["title"] == "Original Group"
        assert detail["group_description"] is None
        assert detail["membership_status"] == "left"
        assert detail["unread_count"] == 1

        search_old = await client.get("/api/v1/search?q=Original", headers=_auth(bob_tok))
        assert search_old.status_code == 200
        assert [c["id"] for c in search_old.json()["conversations"]] == [cid]

        search_new = await client.get("/api/v1/search?q=Renamed", headers=_auth(bob_tok))
        assert search_new.status_code == 200
        assert search_new.json()["conversations"] == []

        # Bob cannot access GET /group (404)
        grp_resp = await client.get(f"/api/v1/conversations/{cid}/group", headers=_auth(bob_tok))
        assert grp_resp.status_code == 404
        assert grp_resp.json()["error"]["code"] == "conversation_unavailable"

        # Bob can read pre-departure history & search, but m3 is excluded
        msgs_resp = await client.get(
            f"/api/v1/conversations/{cid}/messages", headers=_auth(bob_tok)
        )
        assert msgs_resp.status_code == 200, msgs_resp.text
        bodies = [item["body"] for item in msgs_resp.json()["items"]]
        assert "bob pre departure alpha" in bodies
        assert "alice unread pre departure beta" in bodies
        assert "Bob left" in bodies
        assert "alice post departure gamma" not in bodies

        in_search_pre = await client.get(
            f"/api/v1/conversations/{cid}/messages/search?q=beta", headers=_auth(bob_tok)
        )
        assert in_search_pre.status_code == 200
        assert in_search_pre.json()["total_matches"] == 1

        in_search_post = await client.get(
            f"/api/v1/conversations/{cid}/messages/search?q=gamma", headers=_auth(bob_tok)
        )
        assert in_search_post.status_code == 200
        assert in_search_post.json()["matches"] == []

        # Bob clears pre-departure unread count via POST /read
        read_resp = await client.post(
            f"/api/v1/conversations/{cid}/read",
            headers=_auth(bob_tok),
            json={"last_read_seq": m2_seq},
        )
        assert read_resp.status_code == 200, read_resp.text
        assert read_resp.json()["unread_count"] == 0

        # Bob is blocked from send, edit, delete (even within 15 min of m1) -> 403
        send_resp = await client.post(
            f"/api/v1/conversations/{cid}/messages",
            headers=_auth(bob_tok),
            json={"body": "should fail"},
        )
        assert send_resp.status_code == 403
        assert send_resp.json()["error"]["code"] == "message_modification_forbidden"

        edit_resp = await client.patch(
            f"/api/v1/conversations/{cid}/messages/{m1_id}",
            headers=_auth(bob_tok),
            json={"body": "edited"},
        )
        assert edit_resp.status_code == 403
        assert edit_resp.json()["error"]["code"] == "message_modification_forbidden"

        del_resp = await client.delete(
            f"/api/v1/conversations/{cid}/messages/{m1_id}",
            headers=_auth(bob_tok),
        )
        assert del_resp.status_code == 403
        assert del_resp.json()["error"]["code"] == "message_modification_forbidden"

        # Confirmed sidebar removal sets is_discarded=TRUE and emits WS only to Bob
        spy.clear()
        rm_resp = await client.post(
            f"/api/v1/conversations/{cid}/remove-from-sidebar",
            headers=_auth(bob_tok),
        )
        assert rm_resp.status_code == 200, rm_resp.text
        assert rm_resp.json() == {"conversation_id": cid, "removed": True}

        assert len(spy.events) == 1
        ws_uid, ws_event = spy.events[0]
        assert ws_uid == bob_id
        assert ws_event["type"] == "group_sidebar_removed"
        assert ws_event["payload"]["conversation_id"] == cid

        discarded_rows = (
            (
                await db_session.execute(
                    text(
                        "SELECT is_discarded FROM group_membership_intervals "
                        "WHERE conversation_id = :cid AND user_id = :uid"
                    ),
                    {"cid": UUID(cid), "uid": bob_id},
                )
            )
            .scalars()
            .all()
        )
        assert discarded_rows and all(discarded_rows)

        # After sidebar removal: 404 everywhere for Bob
        assert (
            await client.get(f"/api/v1/conversations/{cid}", headers=_auth(bob_tok))
        ).status_code == 404
        assert (
            await client.get(f"/api/v1/conversations/{cid}/messages", headers=_auth(bob_tok))
        ).status_code == 404
        assert (
            await client.post(
                f"/api/v1/conversations/{cid}/remove-from-sidebar", headers=_auth(bob_tok)
            )
        ).status_code == 404

        # Outsider & unauthenticated checks
        assert (
            await client.post(
                f"/api/v1/conversations/{cid}/remove-from-sidebar", headers=_auth(outsider_tok)
            )
        ).status_code == 404
        assert (
            await client.post(f"/api/v1/conversations/{cid}/remove-from-sidebar")
        ).status_code == 401

        # Active group message leaves Bob's is_hidden=TRUE untouched
        m4_resp = await client.post(
            f"/api/v1/conversations/{cid}/messages",
            headers=_auth(alice_tok),
            json={"body": "alice active message delta"},
        )
        assert m4_resp.status_code == 201
        is_hidden = (
            await db_session.execute(
                text(
                    "SELECT is_hidden FROM conversation_members "
                    "WHERE conversation_id = :cid AND user_id = :uid"
                ),
                {"cid": UUID(cid), "uid": bob_id},
            )
        ).scalar_one()
        assert is_hidden is True

        # Exhaust GROUP_SIDEBAR_REMOVE_USER_RULE (20/60s) -> 429 rate_limited
        rate_limiter.reset_all()
        for _ in range(GROUP_SIDEBAR_REMOVE_USER_RULE.max_attempts):
            resp = await client.post(
                f"/api/v1/conversations/{cid}/remove-from-sidebar", headers=_auth(outsider_tok)
            )
            assert resp.status_code == 404
        throttled = await client.post(
            f"/api/v1/conversations/{cid}/remove-from-sidebar", headers=_auth(outsider_tok)
        )
        assert throttled.status_code == 429
        assert throttled.json()["error"]["code"] == "rate_limited"
        assert "retry-after" in {k.lower() for k in throttled.headers}

        # Re-add Bob AFTER sidebar removal -> starts completely fresh (0 discarded/gap messages)
        readd_resp = await client.post(
            f"/api/v1/conversations/{cid}/members",
            headers=_auth(alice_tok),
            json={"user_ids": [str(bob_id)]},
        )
        assert readd_resp.status_code == 200, readd_resp.text

        member_row = (
            await db_session.execute(
                text(
                    "SELECT opened_at, last_read_seq, last_read_at, role, status "
                    "FROM conversation_members "
                    "WHERE conversation_id = :cid AND user_id = :uid"
                ),
                {"cid": UUID(cid), "uid": bob_id},
            )
        ).one()
        assert member_row.status == "active"
        assert member_row.role == "member"
        assert member_row.opened_at is None
        assert member_row.last_read_seq is None
        assert member_row.last_read_at is None

        fresh_msgs = await client.get(
            f"/api/v1/conversations/{cid}/messages", headers=_auth(bob_tok)
        )
        assert fresh_msgs.status_code == 200
        fresh_bodies = [item["body"] for item in fresh_msgs.json()["items"]]
        assert fresh_bodies == ["Alice added Bob"]
    finally:
        app.dependency_overrides.pop(get_realtime_broker, None)


@pytest.mark.asyncio
async def test_readdition_kept_in_sidebar_multi_cycle_gap_exclusion_and_quotes(
    client: AsyncClient,
    db_session: AsyncSession,
    app: FastAPI,
) -> None:
    spy = _SpyRealtimeBroker()
    app.dependency_overrides[get_realtime_broker] = lambda: spy
    try:
        alice_id, alice_tok = await _register_and_login(
            client, email="rc_alice@example.com", username="rc_alice", display_name="Alice"
        )
        bob_id, bob_tok = await _register_and_login(
            client, email="rc_bob@example.com", username="rc_bob", display_name="Bob"
        )
        create_resp = await client.post(
            "/api/v1/conversations/groups",
            headers=_auth(alice_tok),
            json={"name": "Cycle Group", "member_ids": [str(bob_id)]},
        )
        assert create_resp.status_code == 201
        cid = create_resp.json()["conversation"]["id"]

        # Cycle 1: M1 visible to Bob; Bob reads M1
        m1 = (
            await client.post(
                f"/api/v1/conversations/{cid}/messages",
                headers=_auth(alice_tok),
                json={"body": "cycle1 visible one"},
            )
        ).json()
        await client.post(
            f"/api/v1/conversations/{cid}/read",
            headers=_auth(bob_tok),
            json={"last_read_seq": int(m1["seq"])},
        )
        bob_read_before = (
            await db_session.execute(
                text(
                    "SELECT last_read_seq, last_read_at FROM conversation_members "
                    "WHERE conversation_id = :cid AND user_id = :uid"
                ),
                {"cid": UUID(cid), "uid": bob_id},
            )
        ).one()
        assert bob_read_before.last_read_seq == int(m1["seq"])
        assert bob_read_before.last_read_at is not None

        # Bob leaves (keeps in sidebar) -> Gap 1 message M2
        assert (
            await client.post(f"/api/v1/conversations/{cid}/leave", headers=_auth(bob_tok))
        ).status_code == 200
        m2_gap1 = (
            await client.post(
                f"/api/v1/conversations/{cid}/messages",
                headers=_auth(alice_tok),
                json={"body": "gap1 secret message"},
            )
        ).json()

        # Re-add Bob (cycle 2) -> preserves last_read_seq/last_read_at < joined_at
        readd1 = await client.post(
            f"/api/v1/conversations/{cid}/members",
            headers=_auth(alice_tok),
            json={"user_ids": [str(bob_id)]},
        )
        assert readd1.status_code == 200, readd1.text

        bob_after_readd1 = (
            await db_session.execute(
                text(
                    "SELECT last_read_seq, last_read_at, joined_at, opened_at "
                    "FROM conversation_members "
                    "WHERE conversation_id = :cid AND user_id = :uid"
                ),
                {"cid": UUID(cid), "uid": bob_id},
            )
        ).one()
        assert bob_after_readd1.last_read_seq == bob_read_before.last_read_seq
        assert bob_after_readd1.last_read_at == bob_read_before.last_read_at
        assert bob_after_readd1.last_read_at <= bob_after_readd1.joined_at
        assert bob_after_readd1.opened_at is None

        # Bob can quote kept pre-departure M1
        quote_m1 = await client.post(
            f"/api/v1/conversations/{cid}/messages",
            headers=_auth(bob_tok),
            json={"body": "cycle2 quoting m1", "quoted_message_id": m1["id"]},
        )
        assert quote_m1.status_code == 201, quote_m1.text
        assert quote_m1.json()["quoted_message"]["is_visible_to_viewer"] is True

        # Alice sends message quoting Gap 1 message -> WS message_created hides snippet from Bob
        spy.clear()
        quote_gap1 = await client.post(
            f"/api/v1/conversations/{cid}/messages",
            headers=_auth(alice_tok),
            json={"body": "cycle2 quoting hidden", "quoted_message_id": m2_gap1["id"]},
        )
        assert quote_gap1.status_code == 201, quote_gap1.text
        bob_ws_msg = next(
            e for uid, e in spy.events if uid == bob_id and e["type"] == "message_created"
        )
        assert bob_ws_msg["payload"]["conversation"]["membership_status"] == "active"
        assert bob_ws_msg["payload"]["message"]["quoted_message"]["is_visible_to_viewer"] is False
        assert bob_ws_msg["payload"]["message"]["quoted_message"]["body_snippet"] is None

        # Cycle 2 leave -> Gap 2 -> Re-add (cycle 3)
        assert (
            await client.post(f"/api/v1/conversations/{cid}/leave", headers=_auth(bob_tok))
        ).status_code == 200
        await client.post(
            f"/api/v1/conversations/{cid}/messages",
            headers=_auth(alice_tok),
            json={"body": "gap2 secret message"},
        )
        readd2 = await client.post(
            f"/api/v1/conversations/{cid}/members",
            headers=_auth(alice_tok),
            json={"user_ids": [str(bob_id)]},
        )
        assert readd2.status_code == 200, readd2.text

        # Feed & search show union of visible intervals, zero gap1 or gap2 leakage
        feed = await client.get(f"/api/v1/conversations/{cid}/messages", headers=_auth(bob_tok))
        assert feed.status_code == 200
        bodies = [i["body"] for i in feed.json()["items"]]
        assert "cycle1 visible one" in bodies
        assert "cycle2 quoting m1" in bodies
        assert "cycle2 quoting hidden" in bodies
        assert "gap1 secret message" not in bodies
        assert "gap2 secret message" not in bodies

        search_gap1 = await client.get(
            f"/api/v1/conversations/{cid}/messages/search?q=gap1", headers=_auth(bob_tok)
        )
        assert search_gap1.status_code == 200
        assert search_gap1.json()["matches"] == []

        search_gap2 = await client.get(
            f"/api/v1/conversations/{cid}/messages/search?q=gap2", headers=_auth(bob_tok)
        )
        assert search_gap2.status_code == 200
        assert search_gap2.json()["matches"] == []

        # Bob blocks Alice -> Alice cannot re-add Bob after he leaves again
        assert (
            await client.post(f"/api/v1/conversations/{cid}/leave", headers=_auth(bob_tok))
        ).status_code == 200
        block_resp = await client.put(
            f"/api/v1/blocks/{alice_id}",
            headers=_auth(bob_tok),
        )
        assert block_resp.status_code in (200, 201), block_resp.text
        blocked_readd = await client.post(
            f"/api/v1/conversations/{cid}/members",
            headers=_auth(alice_tok),
            json={"user_ids": [str(bob_id)]},
        )
        assert blocked_readd.status_code == 403
        assert blocked_readd.json()["error"]["code"] == "group_member_not_allowed"
    finally:
        app.dependency_overrides.pop(get_realtime_broker, None)


@pytest.mark.asyncio
async def test_concurrent_admins_removing_each_other_preserves_one_admin(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    alice_id, alice_tok = await _register_and_login(
        client, email="conc_rm_a@example.com", username="conc_rm_a", display_name="Alice"
    )
    bob_id, bob_tok = await _register_and_login(
        client, email="conc_rm_b@example.com", username="conc_rm_b", display_name="Bob"
    )
    create_resp = await client.post(
        "/api/v1/conversations/groups",
        headers=_auth(alice_tok),
        json={"name": "Concurrent Remove", "member_ids": [str(bob_id)]},
    )
    assert create_resp.status_code == 201, create_resp.text
    cid = create_resp.json()["conversation"]["id"]
    promote_resp = await client.patch(
        f"/api/v1/conversations/{cid}/members/{bob_id}/role",
        headers=_auth(alice_tok),
        json={"role": "admin"},
    )
    assert promote_resp.status_code == 200, promote_resp.text

    res_a, res_b = await asyncio.gather(
        client.delete(
            f"/api/v1/conversations/{cid}/members/{bob_id}",
            headers=_auth(alice_tok),
        ),
        client.delete(
            f"/api/v1/conversations/{cid}/members/{alice_id}",
            headers=_auth(bob_tok),
        ),
    )

    statuses = sorted([res_a.status_code, res_b.status_code])
    assert statuses in ([200, 404], [200, 409]), (
        f"Unexpected statuses: {res_a.status_code} ({res_a.text}) / "
        f"{res_b.status_code} ({res_b.text})"
    )
    loser = res_a if res_a.status_code != 200 else res_b
    assert loser.json()["error"]["code"] in ("group_member_not_active", "conversation_unavailable")

    rows = (
        await db_session.execute(
            text(
                """
                SELECT user_id, role, left_at
                FROM conversation_members
                WHERE conversation_id = :cid
                """
            ),
            {"cid": UUID(cid)},
        )
    ).all()
    active = [r for r in rows if r.left_at is None]
    active_admins = [r for r in active if r.role == "admin"]
    assert len(active) == 1
    assert len(active_admins) == 1

    notices = (
        await db_session.execute(
            text(
                """
                SELECT system_notice_type
                FROM messages
                WHERE conversation_id = :cid
                  AND system_notice_type = 'member_removed'
                """
            ),
            {"cid": UUID(cid)},
        )
    ).all()
    assert len(notices) == 1


@pytest.mark.asyncio
async def test_concurrent_admins_demoting_each_other_preserves_one_admin(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    alice_id, alice_tok = await _register_and_login(
        client, email="conc_dm_a@example.com", username="conc_dm_a", display_name="Alice"
    )
    bob_id, bob_tok = await _register_and_login(
        client, email="conc_dm_b@example.com", username="conc_dm_b", display_name="Bob"
    )
    create_resp = await client.post(
        "/api/v1/conversations/groups",
        headers=_auth(alice_tok),
        json={"name": "Concurrent Demote", "member_ids": [str(bob_id)]},
    )
    assert create_resp.status_code == 201, create_resp.text
    cid = create_resp.json()["conversation"]["id"]
    promote_resp = await client.patch(
        f"/api/v1/conversations/{cid}/members/{bob_id}/role",
        headers=_auth(alice_tok),
        json={"role": "admin"},
    )
    assert promote_resp.status_code == 200, promote_resp.text

    res_a, res_b = await asyncio.gather(
        client.patch(
            f"/api/v1/conversations/{cid}/members/{bob_id}/role",
            headers=_auth(alice_tok),
            json={"role": "member"},
        ),
        client.patch(
            f"/api/v1/conversations/{cid}/members/{alice_id}/role",
            headers=_auth(bob_tok),
            json={"role": "member"},
        ),
    )

    statuses = sorted([res_a.status_code, res_b.status_code])
    assert statuses == [200, 403], (
        f"Unexpected statuses: {res_a.status_code} ({res_a.text}) / "
        f"{res_b.status_code} ({res_b.text})"
    )
    loser = res_a if res_a.status_code != 200 else res_b
    assert loser.json()["error"]["code"] == "group_admin_required"

    rows = (
        await db_session.execute(
            text(
                """
                SELECT user_id, role, left_at
                FROM conversation_members
                WHERE conversation_id = :cid
                """
            ),
            {"cid": UUID(cid)},
        )
    ).all()
    active = [r for r in rows if r.left_at is None]
    active_admins = [r for r in active if r.role == "admin"]
    assert len(active) == 2
    assert len(active_admins) == 1

    notices = (
        await db_session.execute(
            text(
                """
                SELECT system_notice_type
                FROM messages
                WHERE conversation_id = :cid
                  AND system_notice_type = 'member_demoted'
                """
            ),
            {"cid": UUID(cid)},
        )
    ).all()
    assert len(notices) == 1


@pytest.mark.asyncio
async def test_concurrent_remove_and_leave_yields_single_departure_notice(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    _alice_id, alice_tok = await _register_and_login(
        client, email="conc_rl_a@example.com", username="conc_rl_a", display_name="Alice"
    )
    bob_id, bob_tok = await _register_and_login(
        client, email="conc_rl_b@example.com", username="conc_rl_b", display_name="Bob"
    )
    create_resp = await client.post(
        "/api/v1/conversations/groups",
        headers=_auth(alice_tok),
        json={"name": "Concurrent Remove Leave", "member_ids": [str(bob_id)]},
    )
    assert create_resp.status_code == 201, create_resp.text
    cid = create_resp.json()["conversation"]["id"]

    res_remove, res_leave = await asyncio.gather(
        client.delete(
            f"/api/v1/conversations/{cid}/members/{bob_id}",
            headers=_auth(alice_tok),
        ),
        client.post(
            f"/api/v1/conversations/{cid}/leave",
            headers=_auth(bob_tok),
        ),
    )

    statuses = sorted([res_remove.status_code, res_leave.status_code])
    assert statuses == [200, 409], (
        f"Unexpected statuses: remove={res_remove.status_code} ({res_remove.text}) / "
        f"leave={res_leave.status_code} ({res_leave.text})"
    )
    loser = res_remove if res_remove.status_code != 200 else res_leave
    assert loser.json()["error"]["code"] == "group_member_not_active"

    notices = (
        await db_session.execute(
            text(
                """
                SELECT system_notice_type
                FROM messages
                WHERE conversation_id = :cid
                  AND system_notice_type IN ('member_removed', 'member_left')
                """
            ),
            {"cid": UUID(cid)},
        )
    ).all()
    assert len(notices) == 1

    active_rows = (
        await db_session.execute(
            text(
                """
                SELECT user_id, role
                FROM conversation_members
                WHERE conversation_id = :cid AND left_at IS NULL
                """
            ),
            {"cid": UUID(cid)},
        )
    ).all()
    assert len(active_rows) == 1
    assert active_rows[0].role == "admin"


@pytest.mark.asyncio
async def test_concurrent_demote_and_leave_preserves_admin_invariant(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    _alice_id, alice_tok = await _register_and_login(
        client, email="conc_dl_a@example.com", username="conc_dl_a", display_name="Alice"
    )
    bob_id, bob_tok = await _register_and_login(
        client, email="conc_dl_b@example.com", username="conc_dl_b", display_name="Bob"
    )
    charlie_id, _ = await _register_and_login(
        client, email="conc_dl_c@example.com", username="conc_dl_c", display_name="Charlie"
    )
    create_resp = await client.post(
        "/api/v1/conversations/groups",
        headers=_auth(alice_tok),
        json={"name": "Concurrent Demote Leave", "member_ids": [str(bob_id), str(charlie_id)]},
    )
    assert create_resp.status_code == 201, create_resp.text
    cid = create_resp.json()["conversation"]["id"]
    promote_resp = await client.patch(
        f"/api/v1/conversations/{cid}/members/{bob_id}/role",
        headers=_auth(alice_tok),
        json={"role": "admin"},
    )
    assert promote_resp.status_code == 200, promote_resp.text

    res_demote, res_leave = await asyncio.gather(
        client.patch(
            f"/api/v1/conversations/{cid}/members/{bob_id}/role",
            headers=_auth(alice_tok),
            json={"role": "member"},
        ),
        client.post(
            f"/api/v1/conversations/{cid}/leave",
            headers=_auth(bob_tok),
        ),
    )

    assert res_leave.status_code == 200, res_leave.text
    assert res_demote.status_code in (200, 409), res_demote.text
    if res_demote.status_code == 409:
        assert res_demote.json()["error"]["code"] == "group_member_not_active"

    rows = (
        await db_session.execute(
            text(
                """
                SELECT user_id, role, left_at
                FROM conversation_members
                WHERE conversation_id = :cid
                """
            ),
            {"cid": UUID(cid)},
        )
    ).all()
    active = [r for r in rows if r.left_at is None]
    active_admins = [r for r in active if r.role == "admin"]
    assert len(active) == 2
    assert len(active_admins) >= 1

    left_notices = (
        await db_session.execute(
            text(
                """
                SELECT system_notice_type
                FROM messages
                WHERE conversation_id = :cid
                  AND system_notice_type = 'member_left'
                """
            ),
            {"cid": UUID(cid)},
        )
    ).all()
    assert len(left_notices) == 1
