from __future__ import annotations

from collections.abc import Generator
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.config import Settings
from app.core.rate_limit import (
    GROUP_CREATE_USER_RULE,
    GROUP_MEMBERS_ADD_USER_RULE,
    GROUP_UPDATE_USER_RULE,
    InMemoryRateLimiter,
)
from app.main import create_app
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender
from app.modules.blocking.infrastructure.repository import BlockingRepository
from app.modules.realtime.infrastructure.ticket_store import InMemoryWsTicketStore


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


async def _register_and_login(
    client: httpx.AsyncClient,
    *,
    username: str,
    display_name: str,
    email: str,
) -> tuple[str, dict[str, str]]:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "display_name": display_name,
            "username": username,
            "email": email,
            "password": "Password1!",
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    return str(data["user"]["id"]), {"Authorization": f"Bearer {data['access_token']}"}


@pytest.mark.asyncio
async def test_unified_sidebar_search_dm_guards_and_system_notice_rules(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    alice_id, alice_headers = await _register_and_login(
        client,
        username="uni_alice",
        display_name="Elena",
        email="uni_alice@example.com",
    )
    bob_id, bob_headers = await _register_and_login(
        client,
        username="uni_bob",
        display_name="Marco",
        email="uni_bob@example.com",
    )
    carol_id, _ = await _register_and_login(
        client,
        username="uni_carol",
        display_name="Lucia",
        email="uni_carol@example.com",
    )

    # Seed a group directly with system notices (before POST /groups endpoint exists in Phase 3)
    group_id = uuid4()
    await db_session.execute(
        text(
            """
            INSERT INTO conversations (id, type, created_by_user_id, group_name, group_description,
                                       last_message_at)
            VALUES (:id, 'group', :creator, 'Algorithms Study', 'Weekly prep', now())
            """
        ),
        {"id": str(group_id), "creator": alice_id},
    )
    await db_session.execute(
        text(
            """
            INSERT INTO conversation_members (conversation_id, user_id, role, status,
                                              joined_after_seq)
            VALUES
                (:cid, :alice, 'admin', 'active', NULL),
                (:cid, :bob, 'member', 'active', NULL)
            """
        ),
        {"cid": str(group_id), "alice": alice_id, "bob": bob_id},
    )
    await db_session.execute(
        text(
            """
            INSERT INTO group_membership_intervals (conversation_id, user_id, start_seq, start_at)
            SELECT conversation_id, user_id, 0, joined_at
            FROM conversation_members
            WHERE conversation_id = :cid
            """
        ),
        {"cid": str(group_id)},
    )
    notice_id = uuid4()
    await db_session.execute(
        text(
            """
            INSERT INTO messages (id, conversation_id, sender_id, body, kind, system_notice_type)
            VALUES (:id, :cid, :sender, 'Elena created the group', 'system_notice', 'group_created')
            """
        ),
        {"id": str(notice_id), "cid": str(group_id), "sender": alice_id},
    )
    added_notice_id = uuid4()
    await db_session.execute(
        text(
            """
            INSERT INTO messages (id, conversation_id, sender_id, body, kind, system_notice_type,
                                  system_target_user_id)
            VALUES (:id, :cid, :sender, 'Elena added Lucia', 'system_notice', 'member_added',
                    :target)
            """
        ),
        {
            "id": str(added_notice_id),
            "cid": str(group_id),
            "sender": alice_id,
            "target": carol_id,
        },
    )
    await db_session.commit()

    # 1. Unified sidebar lists group under filter=groups and filter=all, NOT dm or unread
    groups_res = await client.get("/api/v1/conversations?filter=groups", headers=bob_headers)
    assert groups_res.status_code == 200, groups_res.text
    items = groups_res.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == str(group_id)
    assert items[0]["type"] == "group"
    assert items[0]["title"] == "Algorithms Study"
    assert items[0]["partner"] is None
    assert items[0]["group_description"] == "Weekly prep"
    assert items[0]["active_member_count"] == 2
    assert items[0]["viewer_role"] == "member"
    assert items[0]["unread_count"] == 0
    assert items[0]["last_message_kind"] == "system_notice"
    assert items[0]["last_message_preview"] == "Elena added Lucia"

    dm_res = await client.get("/api/v1/conversations?filter=dm", headers=bob_headers)
    assert dm_res.status_code == 200
    assert dm_res.json()["items"] == []

    unread_res = await client.get("/api/v1/conversations?filter=unread", headers=bob_headers)
    assert unread_res.status_code == 200
    assert unread_res.json()["items"] == []

    # 2. Combined search matches group name (non-@ only)
    search_res = await client.get("/api/v1/search?q=Algorithms", headers=bob_headers)
    assert search_res.status_code == 200, search_res.text
    assert [c["id"] for c in search_res.json()["conversations"]] == [str(group_id)]

    at_search_res = await client.get("/api/v1/search?q=@Algorithms", headers=bob_headers)
    assert at_search_res.status_code == 200
    assert at_search_res.json()["conversations"] == []

    # 3. DM-only guards reject hide/clear on groups with 404
    hide_res = await client.post(f"/api/v1/conversations/{group_id}/hide", headers=bob_headers)
    assert hide_res.status_code == 404
    clear_res = await client.post(f"/api/v1/conversations/{group_id}/clear", headers=bob_headers)
    assert clear_res.status_code == 404

    # 4. System-notice immutability: cannot edit, delete, quote, or search
    edit_res = await client.patch(
        f"/api/v1/conversations/{group_id}/messages/{notice_id}",
        headers=alice_headers,
        json={"body": "Hacked"},
    )
    assert edit_res.status_code == 403

    del_res = await client.delete(
        f"/api/v1/conversations/{group_id}/messages/{notice_id}",
        headers=alice_headers,
    )
    assert del_res.status_code == 403

    quote_res = await client.post(
        f"/api/v1/conversations/{group_id}/messages",
        headers=alice_headers,
        json={"body": "Replying to notice", "quoted_message_id": str(notice_id)},
    )
    assert quote_res.status_code == 400

    msg_search_res = await client.get(
        f"/api/v1/conversations/{group_id}/messages/search?q=created",
        headers=alice_headers,
    )
    assert msg_search_res.status_code == 200
    assert msg_search_res.json()["total_matches"] == 0

    # 5. Live US-04 display-name update reflects dynamically in system notices
    rename_user_res = await client.patch(
        "/api/v1/users/me",
        headers=alice_headers,
        json={"display_name": "Elena V."},
    )
    assert rename_user_res.status_code == 200, rename_user_res.text

    feed_res = await client.get(f"/api/v1/conversations/{group_id}/messages", headers=bob_headers)
    assert feed_res.status_code == 200, feed_res.text
    feed_items = feed_res.json()["items"]
    assert feed_items[0]["kind"] == "system_notice"
    assert feed_items[0]["system_notice_type"] == "group_created"
    assert feed_items[0]["body"] == "Elena V. created the group"
    assert feed_items[1]["body"] == "Elena V. added Lucia"


_ALLOWED_ORIGIN = "http://localhost:5173"
_TRUNCATE_SQL = (
    "TRUNCATE TABLE messages, conversation_members, conversations, "
    "user_blocks, password_reset_tokens, device_sessions, users "
    "RESTART IDENTITY CASCADE"
)


async def _truncate_all(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.execute(text(_TRUNCATE_SQL))


@pytest.fixture
def group_ws_env(
    test_settings: Settings,
) -> Generator[tuple[FastAPI, TestClient, InMemoryRateLimiter]]:
    email_sender = FakeEmailSender()
    limiter = InMemoryRateLimiter()
    ticket_store = InMemoryWsTicketStore()
    application = create_app(
        test_settings,
        email_sender=email_sender,
        rate_limiter=limiter,
        ws_ticket_store=ticket_store,
    )
    with TestClient(application) as tc:
        assert tc.portal is not None
        tc.portal.call(_truncate_all, application.state.db_engine)
        try:
            yield application, tc, limiter
        finally:
            tc.portal.call(_truncate_all, application.state.db_engine)
            email_sender.clear()
            limiter.reset_all()


@pytest.mark.asyncio
async def test_create_group_valid_2_member_and_messaging(
    client: httpx.AsyncClient,
) -> None:
    alice_id, alice_headers = await _register_and_login(
        client,
        username="cg_alice",
        display_name="Elena",
        email="cg_alice@example.com",
    )
    bob_id, bob_headers = await _register_and_login(
        client,
        username="cg_bob",
        display_name="Marco",
        email="cg_bob@example.com",
    )

    res = await client.post(
        "/api/v1/conversations/groups",
        headers=alice_headers,
        json={
            "name": "  Study  Group  ",
            "description": "Line 1\nLine 2",
            "member_ids": [bob_id, bob_id],
        },
    )
    assert res.status_code == 201, res.text
    assert res.headers.get("cache-control") == "no-store"
    data = res.json()

    conv = data["conversation"]
    assert conv["type"] == "group"
    assert conv["title"] == "Study  Group"
    assert conv["partner"] is None
    assert conv["group_description"] == "Line 1\nLine 2"
    assert conv["active_member_count"] == 2
    assert conv["viewer_role"] == "admin"
    assert conv["unread_count"] == 0
    assert conv["last_message_kind"] == "system_notice"
    assert conv["last_message_preview"] == "Elena created the group"

    group = data["group"]
    assert group["id"] == conv["id"]
    assert group["name"] == "Study  Group"
    assert group["description"] == "Line 1\nLine 2"
    assert group["active_member_count"] == 2
    assert group["max_members"] == 100
    assert group["viewer_role"] == "admin"
    roles_by_id = {m["id"]: m["role"] for m in group["members"]}
    assert roles_by_id == {alice_id: "admin", bob_id: "member"}

    notice = data["system_notice"]
    assert notice["kind"] == "system_notice"
    assert notice["system_notice_type"] == "group_created"
    assert notice["body"] == "Elena created the group"
    assert notice["sender_id"] == alice_id
    assert notice["sender_display_name"] == "Elena"

    # Both creator and member see it in unified sidebar and groups filter with unread_count == 0
    for headers, expected_role in ((alice_headers, "admin"), (bob_headers, "member")):
        groups_res = await client.get("/api/v1/conversations?filter=groups", headers=headers)
        assert groups_res.status_code == 200
        items = groups_res.json()["items"]
        assert len(items) == 1
        assert items[0]["id"] == conv["id"]
        assert items[0]["viewer_role"] == expected_role
        assert items[0]["unread_count"] == 0

    # Plain-text messaging works inside the newly created group
    send_res = await client.post(
        f"/api/v1/conversations/{conv['id']}/messages",
        headers=bob_headers,
        json={"body": "Hello team!"},
    )
    assert send_res.status_code == 201, send_res.text
    msg = send_res.json()
    assert msg["sender_display_name"] == "Marco"
    assert msg["kind"] == "user_message"

    alice_feed = await client.get(
        f"/api/v1/conversations/{conv['id']}/messages",
        headers=alice_headers,
    )
    assert alice_feed.status_code == 200
    feed_items = alice_feed.json()["items"]
    assert len(feed_items) == 2
    assert feed_items[0]["kind"] == "system_notice"
    assert feed_items[1]["body"] == "Hello team!"
    assert feed_items[1]["sender_display_name"] == "Marco"


@pytest.mark.asyncio
async def test_create_group_100_members_succeeds_and_101_rejected(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    _, alice_headers = await _register_and_login(
        client,
        username="cg100_alice",
        display_name="Owner",
        email="cg100_alice@example.com",
    )
    member_ids: list[str] = []
    for i in range(100):
        uid = await _create_user(db_session, f"cg100_u{i}")
        member_ids.append(str(uid))
    await db_session.commit()

    # 101 total participants (creator + 100 others) -> 422
    too_many = await client.post(
        "/api/v1/conversations/groups",
        headers=alice_headers,
        json={"name": "Too Big", "member_ids": member_ids},
    )
    assert too_many.status_code == 422, too_many.text
    assert "member_ids" in too_many.json()["error"]["field_errors"]

    # Exactly 100 total participants (creator + 99 others) -> 201
    ok = await client.post(
        "/api/v1/conversations/groups",
        headers=alice_headers,
        json={"name": "Full Room", "member_ids": member_ids[:99]},
    )
    assert ok.status_code == 201, ok.text
    assert ok.json()["group"]["active_member_count"] == 100


@pytest.mark.asyncio
async def test_create_group_validation_auth_and_invalid_members(
    client: httpx.AsyncClient,
) -> None:
    # Unauthenticated -> 401
    unauth = await client.post(
        "/api/v1/conversations/groups",
        json={"name": "No Auth", "member_ids": [str(uuid4())]},
    )
    assert unauth.status_code == 401

    _, alice_headers = await _register_and_login(
        client,
        username="cgval_alice",
        display_name="Alice",
        email="cgval_alice@example.com",
    )
    bob_id, _ = await _register_and_login(
        client,
        username="cgval_bob",
        display_name="Bob",
        email="cgval_bob@example.com",
    )

    # Empty, whitespace-only, >100 chars, newline/control char names -> 422
    for bad_name in ("", "   ", "\n\t", "A" * 101, "Line1\nLine2", "Bad\x00Name"):
        res = await client.post(
            "/api/v1/conversations/groups",
            headers=alice_headers,
            json={"name": bad_name, "member_ids": [bob_id]},
        )
        assert res.status_code == 422, f"Expected 422 for name={bad_name!r}, got {res.text}"
        assert "name" in res.json()["error"]["field_errors"]

    # Description >500 chars or control char -> 422
    for bad_desc in ("D" * 501, "Desc\x00Bad"):
        res = await client.post(
            "/api/v1/conversations/groups",
            headers=alice_headers,
            json={"name": "Valid", "description": bad_desc, "member_ids": [bob_id]},
        )
        assert res.status_code == 422, f"Expected 422 for desc, got {res.text}"
        assert "description" in res.json()["error"]["field_errors"]

    # Use a fresh user for participant-bound checks to stay under GROUP_CREATE_USER_RULE (10/60s)
    charlie_id, charlie_headers = await _register_and_login(
        client,
        username="cgval_charlie",
        display_name="Charlie",
        email="cgval_charlie@example.com",
    )

    # 0 other participants -> 422
    empty_members = await client.post(
        "/api/v1/conversations/groups",
        headers=charlie_headers,
        json={"name": "Solo", "member_ids": []},
    )
    assert empty_members.status_code == 422
    assert "member_ids" in empty_members.json()["error"]["field_errors"]

    # Self-selection -> 422
    self_only = await client.post(
        "/api/v1/conversations/groups",
        headers=charlie_headers,
        json={"name": "Self", "member_ids": [charlie_id]},
    )
    assert self_only.status_code == 422
    assert "member_ids" in self_only.json()["error"]["field_errors"]

    self_plus_other = await client.post(
        "/api/v1/conversations/groups",
        headers=charlie_headers,
        json={"name": "SelfPlus", "member_ids": [charlie_id, bob_id]},
    )
    assert self_plus_other.status_code == 422
    assert "member_ids" in self_plus_other.json()["error"]["field_errors"]

    # Non-existent or malformed user ID -> 400 group_invalid_members
    missing_user = await client.post(
        "/api/v1/conversations/groups",
        headers=charlie_headers,
        json={"name": "Ghost", "member_ids": [str(uuid4())]},
    )
    assert missing_user.status_code == 400
    assert missing_user.json()["error"]["code"] == "group_invalid_members"

    malformed_user = await client.post(
        "/api/v1/conversations/groups",
        headers=charlie_headers,
        json={"name": "Malformed", "member_ids": ["not-a-uuid"]},
    )
    assert malformed_user.status_code == 400
    assert malformed_user.json()["error"]["code"] == "group_invalid_members"

    # Zero groups created by any failed attempt
    for headers in (alice_headers, charlie_headers):
        listed = await client.get("/api/v1/conversations?filter=groups", headers=headers)
        assert listed.status_code == 200
        assert listed.json()["items"] == []


@pytest.mark.asyncio
async def test_create_group_rate_limit(
    client: httpx.AsyncClient,
) -> None:
    _, alice_headers = await _register_and_login(
        client,
        username="cgrl_alice",
        display_name="Alice",
        email="cgrl_alice@example.com",
    )
    bob_id, _ = await _register_and_login(
        client,
        username="cgrl_bob",
        display_name="Bob",
        email="cgrl_bob@example.com",
    )

    for i in range(GROUP_CREATE_USER_RULE.max_attempts):
        res = await client.post(
            "/api/v1/conversations/groups",
            headers=alice_headers,
            json={"name": f"Group {i}", "member_ids": [bob_id]},
        )
        assert res.status_code == 201, res.text

    limited = await client.post(
        "/api/v1/conversations/groups",
        headers=alice_headers,
        json={"name": "Overflow", "member_ids": [bob_id]},
    )
    assert limited.status_code == 429
    assert limited.headers.get("retry-after") is not None


def test_create_group_delivers_live_ws_event_to_all_initial_members(
    group_ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = group_ws_env
    alice = tc.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Elena",
            "username": "cgws_alice",
            "email": "cgws_alice@example.com",
            "password": "StrongPass123!",
        },
    ).json()
    bob = tc.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Marco",
            "username": "cgws_bob",
            "email": "cgws_bob@example.com",
            "password": "StrongPass123!",
        },
    ).json()
    alice_headers = {"Authorization": f"Bearer {alice['access_token']}"}
    bob_headers = {"Authorization": f"Bearer {bob['access_token']}"}

    alice_ticket = tc.post("/api/v1/auth/ws-ticket", headers=alice_headers).json()["ticket"]
    bob_ticket = tc.post("/api/v1/auth/ws-ticket", headers=bob_headers).json()["ticket"]

    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_ticket}",
            headers={"origin": _ALLOWED_ORIGIN},
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_ticket}",
            headers={"origin": _ALLOWED_ORIGIN},
        ) as ws_bob,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"

        create_res = tc.post(
            "/api/v1/conversations/groups",
            headers=alice_headers,
            json={
                "name": "Live Group",
                "description": "Sync test",
                "member_ids": [bob["user"]["id"]],
            },
        )
        assert create_res.status_code == 201, create_res.text
        created_id = create_res.json()["conversation"]["id"]

        ev_alice = ws_alice.receive_json()
        ev_bob = ws_bob.receive_json()

        assert ev_alice["v"] == 1
        assert ev_alice["type"] == "group_created"
        assert ev_alice["payload"]["conversation"]["id"] == created_id
        assert ev_alice["payload"]["conversation"]["viewer_role"] == "admin"
        assert ev_alice["payload"]["conversation"]["membership_status"] == "active"
        assert ev_alice["payload"]["system_notice"]["body"] == "Elena created the group"

        assert ev_bob["v"] == 1
        assert ev_bob["type"] == "group_created"
        assert ev_bob["payload"]["conversation"]["id"] == created_id
        assert ev_bob["payload"]["conversation"]["viewer_role"] == "member"
        assert ev_bob["payload"]["conversation"]["membership_status"] == "active"
        assert ev_bob["payload"]["system_notice"]["body"] == "Elena created the group"


@pytest.mark.asyncio
async def test_add_group_members_single_batch_and_post_join_boundary(
    client: httpx.AsyncClient,
) -> None:
    alice_id, alice_headers = await _register_and_login(
        client,
        username="agm_alice",
        display_name="Elena",
        email="agm_alice@example.com",
    )
    bob_id, bob_headers = await _register_and_login(
        client,
        username="agm_bob",
        display_name="Marco",
        email="agm_bob@example.com",
    )
    carol_id, carol_headers = await _register_and_login(
        client,
        username="agm_carol",
        display_name="Lucia",
        email="agm_carol@example.com",
    )
    dave_id, dave_headers = await _register_and_login(
        client,
        username="agm_dave",
        display_name="Tomas",
        email="agm_dave@example.com",
    )

    create_res = await client.post(
        "/api/v1/conversations/groups",
        headers=alice_headers,
        json={"name": "History Group", "member_ids": [bob_id]},
    )
    assert create_res.status_code == 201, create_res.text
    group_id = create_res.json()["conversation"]["id"]

    # Send 5 pre-join messages including a unique searchable keyword
    pre_join_ids: list[str] = []
    for idx in range(5):
        msg_res = await client.post(
            f"/api/v1/conversations/{group_id}/messages",
            headers=alice_headers if idx % 2 == 0 else bob_headers,
            json={"body": f"Secret prejoin_{idx} message"},
        )
        assert msg_res.status_code == 201, msg_res.text
        pre_join_ids.append(msg_res.json()["id"])

    # Admin adds Carol and Dave in one batch -> 1 member_added notice per added user
    add_res = await client.post(
        f"/api/v1/conversations/{group_id}/members",
        headers=alice_headers,
        json={"user_ids": [carol_id, dave_id, carol_id]},
    )
    assert add_res.status_code == 200, add_res.text
    add_data = add_res.json()
    assert add_data["group"]["active_member_count"] == 4
    assert add_data["group"]["max_members"] == 100
    assert add_data["group"]["viewer_role"] == "admin"
    added_ids = {m["id"] for m in add_data["added_members"]}
    assert added_ids == {carol_id, dave_id}
    assert all(m["role"] == "member" for m in add_data["added_members"])
    assert len(add_data["system_notices"]) == 2
    notice_bodies = {n["body"] for n in add_data["system_notices"]}
    assert notice_bodies == {"Elena added Lucia", "Elena added Tomas"}
    assert all(n["kind"] == "system_notice" for n in add_data["system_notices"])
    assert all(n["system_notice_type"] == "member_added" for n in add_data["system_notices"])
    assert all(n["sender_id"] == alice_id for n in add_data["system_notices"])

    # Newly added member sees group in sidebar with unread_count == 0
    carol_groups = await client.get("/api/v1/conversations?filter=groups", headers=carol_headers)
    assert carol_groups.status_code == 200
    assert len(carol_groups.json()["items"]) == 1
    assert carol_groups.json()["items"][0]["id"] == group_id
    assert carol_groups.json()["items"][0]["viewer_role"] == "member"
    assert carol_groups.json()["items"][0]["unread_count"] == 0

    # Post-join feed: Carol sees 0 pre-join messages and only the 2 member_added notices
    carol_feed = await client.get(
        f"/api/v1/conversations/{group_id}/messages?limit=50",
        headers=carol_headers,
    )
    assert carol_feed.status_code == 200, carol_feed.text
    carol_feed_data = carol_feed.json()
    assert carol_feed_data["has_more"] is False
    assert all("prejoin_" not in item["body"] for item in carol_feed_data["items"])
    assert {item["system_notice_type"] for item in carol_feed_data["items"]} == {"member_added"}

    # Post-join pagination with before cursor cannot reach pre-join messages
    from datetime import datetime as dt

    from app.modules.messaging.application.cursor import encode_message_cursor

    first_item = min(carol_feed_data["items"], key=lambda item: item["seq"])
    cursor = encode_message_cursor(
        dt.fromisoformat(first_item["created_at"].replace("Z", "+00:00")),
        int(first_item["seq"]),
    )
    older_page = await client.get(
        f"/api/v1/conversations/{group_id}/messages?before={cursor}&limit=10",
        headers=carol_headers,
    )
    assert older_page.status_code == 200
    assert older_page.json()["items"] == []

    # Post-join in-conversation search returns 0 pre-join matches
    search_pre = await client.get(
        f"/api/v1/conversations/{group_id}/messages/search?q=prejoin_",
        headers=carol_headers,
    )
    assert search_pre.status_code == 200
    assert search_pre.json()["total_matches"] == 0
    assert search_pre.json()["matches"] == []

    # Older member replies quoting a pre-join message -> Carol sees suppressed snippet
    quote_reply = await client.post(
        f"/api/v1/conversations/{group_id}/messages",
        headers=alice_headers,
        json={"body": "Following up on earlier note", "quoted_message_id": pre_join_ids[0]},
    )
    assert quote_reply.status_code == 201, quote_reply.text

    carol_after_quote = await client.get(
        f"/api/v1/conversations/{group_id}/messages",
        headers=carol_headers,
    )
    assert carol_after_quote.status_code == 200
    reply_for_carol = next(
        i for i in carol_after_quote.json()["items"] if i["id"] == quote_reply.json()["id"]
    )
    assert reply_for_carol["quoted_message"] is not None
    assert reply_for_carol["quoted_message"]["is_visible_to_viewer"] is False
    assert reply_for_carol["quoted_message"]["body_snippet"] is None
    assert reply_for_carol["quoted_message"]["sender_id"] is None
    assert reply_for_carol["quoted_message"]["sender_display_name"] is None
    assert reply_for_carol["quoted_message"]["is_deleted"] is None

    # Older member still sees full quoted snippet
    alice_after_quote = await client.get(
        f"/api/v1/conversations/{group_id}/messages",
        headers=alice_headers,
    )
    reply_for_alice = next(
        i for i in alice_after_quote.json()["items"] if i["id"] == quote_reply.json()["id"]
    )
    assert reply_for_alice["quoted_message"]["is_visible_to_viewer"] is True
    assert "prejoin_0" in reply_for_alice["quoted_message"]["body_snippet"]

    # Newly added member CAN search post-join messages
    search_post = await client.get(
        f"/api/v1/conversations/{group_id}/messages/search?q=Following",
        headers=dave_headers,
    )
    assert search_post.status_code == 200
    assert search_post.json()["total_matches"] == 1


@pytest.mark.asyncio
async def test_add_group_members_errors_duplicates_auth_and_permissions(
    client: httpx.AsyncClient,
) -> None:
    alice_id, alice_headers = await _register_and_login(
        client,
        username="agmerr_alice",
        display_name="Alice",
        email="agmerr_alice@example.com",
    )
    bob_id, bob_headers = await _register_and_login(
        client,
        username="agmerr_bob",
        display_name="Bob",
        email="agmerr_bob@example.com",
    )
    carol_id, carol_headers = await _register_and_login(
        client,
        username="agmerr_carol",
        display_name="Carol",
        email="agmerr_carol@example.com",
    )

    create_res = await client.post(
        "/api/v1/conversations/groups",
        headers=alice_headers,
        json={"name": "Perm Group", "member_ids": [bob_id]},
    )
    assert create_res.status_code == 201
    group_id = create_res.json()["conversation"]["id"]

    # Unauthenticated -> 401
    unauth = await client.post(
        f"/api/v1/conversations/{group_id}/members",
        json={"user_ids": [carol_id]},
    )
    assert unauth.status_code == 401

    # Non-member -> 404 conversation_unavailable
    non_member = await client.post(
        f"/api/v1/conversations/{group_id}/members",
        headers=carol_headers,
        json={"user_ids": [carol_id]},
    )
    assert non_member.status_code == 404
    assert non_member.json()["error"]["code"] == "conversation_unavailable"

    # Regular Member -> 403 group_admin_required
    reg_member = await client.post(
        f"/api/v1/conversations/{group_id}/members",
        headers=bob_headers,
        json={"user_ids": [carol_id]},
    )
    assert reg_member.status_code == 403
    assert reg_member.json()["error"]["code"] == "group_admin_required"

    # Empty user_ids -> 422
    empty = await client.post(
        f"/api/v1/conversations/{group_id}/members",
        headers=alice_headers,
        json={"user_ids": []},
    )
    assert empty.status_code == 422

    # Duplicate active member (bob) and self (alice) -> 409 group_member_already_exists
    dup_bob = await client.post(
        f"/api/v1/conversations/{group_id}/members",
        headers=alice_headers,
        json={"user_ids": [bob_id]},
    )
    assert dup_bob.status_code == 409
    assert dup_bob.json()["error"]["code"] == "group_member_already_exists"

    dup_self = await client.post(
        f"/api/v1/conversations/{group_id}/members",
        headers=alice_headers,
        json={"user_ids": [alice_id]},
    )
    assert dup_self.status_code == 409
    assert dup_self.json()["error"]["code"] == "group_member_already_exists"

    # Non-existent and malformed user IDs -> 400 group_invalid_members
    missing = await client.post(
        f"/api/v1/conversations/{group_id}/members",
        headers=alice_headers,
        json={"user_ids": [str(uuid4())]},
    )
    assert missing.status_code == 400
    assert missing.json()["error"]["code"] == "group_invalid_members"

    malformed = await client.post(
        f"/api/v1/conversations/{group_id}/members",
        headers=alice_headers,
        json={"user_ids": ["not-a-uuid"]},
    )
    assert malformed.status_code == 400
    assert malformed.json()["error"]["code"] == "group_invalid_members"

    # DM conversation ID -> 404 conversation_unavailable
    dm_res = await client.post(
        "/api/v1/conversations/dm",
        headers=alice_headers,
        json={"recipient_id": bob_id},
    )
    assert dm_res.status_code in (200, 201)
    dm_id = dm_res.json()["conversation"]["id"]
    on_dm = await client.post(
        f"/api/v1/conversations/{dm_id}/members",
        headers=alice_headers,
        json={"user_ids": [carol_id]},
    )
    assert on_dm.status_code == 404
    assert on_dm.json()["error"]["code"] == "conversation_unavailable"


@pytest.mark.asyncio
async def test_add_group_members_100_cap_atomic_batch_and_concurrent_race(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    import asyncio

    _, alice_headers = await _register_and_login(
        client,
        username="agmcap_alice",
        display_name="Owner",
        email="agmcap_alice@example.com",
    )
    admin2_id, admin2_headers = await _register_and_login(
        client,
        username="agmcap_admin2",
        display_name="CoAdmin",
        email="agmcap_admin2@example.com",
    )
    # Create 99 more users: 96 initial + 3 overflow candidates
    extra_ids: list[str] = []
    for i in range(99):
        uid = await _create_user(db_session, f"agmcap_u{i}")
        extra_ids.append(str(uid))
    await db_session.commit()

    # Initial group: alice + admin2 + 96 users = 98 active members
    create_res = await client.post(
        "/api/v1/conversations/groups",
        headers=alice_headers,
        json={"name": "Cap Group", "member_ids": [admin2_id, *extra_ids[:96]]},
    )
    assert create_res.status_code == 201, create_res.text
    group_id = create_res.json()["conversation"]["id"]

    # Promote admin2 directly in DB so two Admins can race concurrently (US-19 lands in Sprint 7)
    await db_session.execute(
        text(
            """
            UPDATE conversation_members
            SET role = 'admin'
            WHERE conversation_id = :cid AND user_id = :uid
            """
        ),
        {"cid": group_id, "uid": admin2_id},
    )
    await db_session.commit()

    overflow_3 = extra_ids[96:99]

    # 98 + 3 = 101 > 100 -> atomic 409 rejection, 0 added
    batch_fail = await client.post(
        f"/api/v1/conversations/{group_id}/members",
        headers=alice_headers,
        json={"user_ids": overflow_3},
    )
    assert batch_fail.status_code == 409, batch_fail.text
    assert batch_fail.json()["error"]["code"] == "group_member_limit_reached"

    # Verify still 98 active members
    cnt_row = await db_session.execute(
        text(
            "SELECT COUNT(*)::int FROM conversation_members "
            "WHERE conversation_id = :cid AND status = 'active'"
        ),
        {"cid": group_id},
    )
    assert cnt_row.scalar_one() == 98

    # Bring to 99 members
    to_99 = await client.post(
        f"/api/v1/conversations/{group_id}/members",
        headers=alice_headers,
        json={"user_ids": [overflow_3[0]]},
    )
    assert to_99.status_code == 200, to_99.text
    assert to_99.json()["group"]["active_member_count"] == 99

    # Concurrent 99+1 race between two Admins adding different users
    res_a, res_b = await asyncio.gather(
        client.post(
            f"/api/v1/conversations/{group_id}/members",
            headers=alice_headers,
            json={"user_ids": [overflow_3[1]]},
        ),
        client.post(
            f"/api/v1/conversations/{group_id}/members",
            headers=admin2_headers,
            json={"user_ids": [overflow_3[2]]},
        ),
    )
    statuses = sorted([res_a.status_code, res_b.status_code])
    assert statuses == [200, 409], f"Expected [200, 409], got {statuses}"
    failed = res_a if res_a.status_code == 409 else res_b
    assert failed.json()["error"]["code"] == "group_member_limit_reached"

    final_cnt = await db_session.execute(
        text(
            "SELECT COUNT(*)::int FROM conversation_members "
            "WHERE conversation_id = :cid AND status = 'active'"
        ),
        {"cid": group_id},
    )
    assert final_cnt.scalar_one() == 100


@pytest.mark.asyncio
async def test_add_group_members_rate_limit(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    _, alice_headers = await _register_and_login(
        client,
        username="agmrl_alice",
        display_name="Alice",
        email="agmrl_alice@example.com",
    )
    bob_id, _ = await _register_and_login(
        client,
        username="agmrl_bob",
        display_name="Bob",
        email="agmrl_bob@example.com",
    )
    create_res = await client.post(
        "/api/v1/conversations/groups",
        headers=alice_headers,
        json={"name": "RL Group", "member_ids": [bob_id]},
    )
    assert create_res.status_code == 201
    group_id = create_res.json()["conversation"]["id"]

    user_ids: list[str] = []
    for i in range(GROUP_MEMBERS_ADD_USER_RULE.max_attempts + 1):
        uid = await _create_user(db_session, f"agmrl_u{i}")
        user_ids.append(str(uid))
    await db_session.commit()

    for i in range(GROUP_MEMBERS_ADD_USER_RULE.max_attempts):
        res = await client.post(
            f"/api/v1/conversations/{group_id}/members",
            headers=alice_headers,
            json={"user_ids": [user_ids[i]]},
        )
        assert res.status_code == 200, res.text

    limited = await client.post(
        f"/api/v1/conversations/{group_id}/members",
        headers=alice_headers,
        json={"user_ids": [user_ids[-1]]},
    )
    assert limited.status_code == 429
    assert limited.headers.get("retry-after") is not None


def test_add_group_members_delivers_live_ws_event_to_existing_and_new_members(
    group_ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = group_ws_env
    alice = tc.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Elena",
            "username": "agmws_alice",
            "email": "agmws_alice@example.com",
            "password": "StrongPass123!",
        },
    ).json()
    bob = tc.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Marco",
            "username": "agmws_bob",
            "email": "agmws_bob@example.com",
            "password": "StrongPass123!",
        },
    ).json()
    carol = tc.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Lucia",
            "username": "agmws_carol",
            "email": "agmws_carol@example.com",
            "password": "StrongPass123!",
        },
    ).json()

    alice_headers = {"Authorization": f"Bearer {alice['access_token']}"}
    bob_headers = {"Authorization": f"Bearer {bob['access_token']}"}
    carol_headers = {"Authorization": f"Bearer {carol['access_token']}"}

    create_res = tc.post(
        "/api/v1/conversations/groups",
        headers=alice_headers,
        json={"name": "WS Members Group", "member_ids": [bob["user"]["id"]]},
    )
    assert create_res.status_code == 201
    group_id = create_res.json()["conversation"]["id"]

    alice_ticket = tc.post("/api/v1/auth/ws-ticket", headers=alice_headers).json()["ticket"]
    bob_ticket = tc.post("/api/v1/auth/ws-ticket", headers=bob_headers).json()["ticket"]
    carol_ticket = tc.post("/api/v1/auth/ws-ticket", headers=carol_headers).json()["ticket"]

    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_ticket}",
            headers={"origin": _ALLOWED_ORIGIN},
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_ticket}",
            headers={"origin": _ALLOWED_ORIGIN},
        ) as ws_bob,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={carol_ticket}",
            headers={"origin": _ALLOWED_ORIGIN},
        ) as ws_carol,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"
        assert ws_carol.receive_json()["type"] == "connected"

        add_res = tc.post(
            f"/api/v1/conversations/{group_id}/members",
            headers=alice_headers,
            json={"user_ids": [carol["user"]["id"]]},
        )
        assert add_res.status_code == 200, add_res.text

        for ws, expected_role in ((ws_alice, "admin"), (ws_bob, "member"), (ws_carol, "member")):
            ev = ws.receive_json()
            assert ev["v"] == 1
            assert ev["type"] == "group_members_added"
            assert ev["payload"]["conversation"]["id"] == group_id
            assert ev["payload"]["conversation"]["viewer_role"] == expected_role
            assert ev["payload"]["active_member_count"] == 3
            assert [m["id"] for m in ev["payload"]["added_members"]] == [carol["user"]["id"]]
            assert len(ev["payload"]["system_notices"]) == 1
            assert ev["payload"]["system_notices"][0]["body"] == "Elena added Lucia"


@pytest.mark.asyncio
async def test_group_blocking_create_add_discreet_atomic_and_unblock_restore(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    alice_id, alice_headers = await _register_and_login(
        client,
        username="gblk_alice",
        display_name="Alice Blocker",
        email="gblk_alice@example.com",
    )
    bob_id, bob_headers = await _register_and_login(
        client,
        username="gblk_bob",
        display_name="Bob Blocked",
        email="gblk_bob@example.com",
    )
    carol_id, _ = await _register_and_login(
        client,
        username="gblk_carol",
        display_name="Carol Neutral",
        email="gblk_carol@example.com",
    )

    # Alice blocks Bob
    block_res = await client.put(
        f"/api/v1/blocks/{bob_id}",
        headers=alice_headers,
    )
    assert block_res.status_code == 200, block_res.text

    # (a) Bob cannot create a group with {Alice} alone or {Alice, Carol} (atomic, discreet)
    for member_ids in ([alice_id], [alice_id, carol_id]):
        create_res = await client.post(
            "/api/v1/conversations/groups",
            headers=bob_headers,
            json={"name": "Blocked Create", "member_ids": member_ids},
        )
        assert create_res.status_code == 403, create_res.text
        err = create_res.json()["error"]
        assert err["code"] == "group_member_not_allowed"
        assert err["message"] == "Some selected users cannot be added to this group."
        assert "block" not in err["message"].lower()
        assert "alice" not in err["message"].lower()

    # Verify zero groups were created for Bob or Carol
    cnt_groups = await db_session.execute(
        text(
            """
            SELECT COUNT(*)::int FROM conversations c
            JOIN conversation_members cm ON cm.conversation_id = c.id
            WHERE c.type = 'group' AND cm.user_id IN (:bob, :carol)
            """
        ),
        {"bob": bob_id, "carol": carol_id},
    )
    assert cnt_groups.scalar_one() == 0

    # Create a group where Bob is Admin and Carol is Regular Member (Alice not in group)
    dave_id, _ = await _register_and_login(
        client,
        username="gblk_dave",
        display_name="Dave Extra",
        email="gblk_dave@example.com",
    )
    bob_group_res = await client.post(
        "/api/v1/conversations/groups",
        headers=bob_headers,
        json={"name": "Bob Admin Group", "member_ids": [carol_id]},
    )
    assert bob_group_res.status_code == 201, bob_group_res.text
    bob_group_id = bob_group_res.json()["conversation"]["id"]

    # (b) Blocked Admin Bob cannot add {Alice} alone or {Alice, Dave} (atomic, discreet)
    for user_ids in ([alice_id], [alice_id, dave_id]):
        add_res = await client.post(
            f"/api/v1/conversations/{bob_group_id}/members",
            headers=bob_headers,
            json={"user_ids": user_ids},
        )
        assert add_res.status_code == 403, add_res.text
        err = add_res.json()["error"]
        assert err["code"] == "group_member_not_allowed"
        assert err["message"] == "Some selected users cannot be added to this group."
        assert "block" not in err["message"].lower()
        assert "alice" not in err["message"].lower()

    # Neither Alice nor Dave was added, and only 1 creation notice exists
    member_cnt = await db_session.execute(
        text(
            "SELECT COUNT(*)::int FROM conversation_members "
            "WHERE conversation_id = :cid AND status = 'active'"
        ),
        {"cid": bob_group_id},
    )
    assert member_cnt.scalar_one() == 2

    notice_cnt = await db_session.execute(
        text(
            "SELECT COUNT(*)::int FROM messages "
            "WHERE conversation_id = :cid AND kind = 'system_notice'"
        ),
        {"cid": bob_group_id},
    )
    assert notice_cnt.scalar_one() == 1

    # (c) Alice unblocks Bob -> group creation and addition are immediately restored
    unblock_res = await client.delete(
        f"/api/v1/blocks/{bob_id}",
        headers=alice_headers,
    )
    assert unblock_res.status_code in (200, 204), unblock_res.text

    create_after_unblock = await client.post(
        "/api/v1/conversations/groups",
        headers=bob_headers,
        json={"name": "Restored Create", "member_ids": [alice_id]},
    )
    assert create_after_unblock.status_code == 201, create_after_unblock.text

    add_after_unblock = await client.post(
        f"/api/v1/conversations/{bob_group_id}/members",
        headers=bob_headers,
        json={"user_ids": [alice_id]},
    )
    assert add_after_unblock.status_code == 200, add_after_unblock.text
    assert add_after_unblock.json()["group"]["active_member_count"] == 3


@pytest.mark.asyncio
async def test_shared_group_continuity_under_one_way_and_mutual_blocks(
    client: httpx.AsyncClient,
) -> None:
    alice_id, alice_headers = await _register_and_login(
        client,
        username="gcont_alice",
        display_name="Alice",
        email="gcont_alice@example.com",
    )
    bob_id, bob_headers = await _register_and_login(
        client,
        username="gcont_bob",
        display_name="Bob",
        email="gcont_bob@example.com",
    )

    create_res = await client.post(
        "/api/v1/conversations/groups",
        headers=alice_headers,
        json={"name": "Shared Continuity", "member_ids": [bob_id]},
    )
    assert create_res.status_code == 201, create_res.text
    group_id = create_res.json()["conversation"]["id"]

    # One-way block: Alice blocks Bob
    assert (
        await client.put(
            f"/api/v1/blocks/{bob_id}",
            headers=alice_headers,
        )
    ).status_code == 200

    for headers in (alice_headers, bob_headers):
        summary = await client.get(f"/api/v1/conversations/{group_id}", headers=headers)
        assert summary.status_code == 200
        assert summary.json()["can_modify_messages"] is True
        assert summary.json()["is_blocked_by_me"] is False

    # Bob sends, edits, quotes, and searches in the shared group normally
    bob_msg = await client.post(
        f"/api/v1/conversations/{group_id}/messages",
        headers=bob_headers,
        json={"body": "continuity hello"},
    )
    assert bob_msg.status_code == 201, bob_msg.text
    bob_msg_id = bob_msg.json()["id"]

    bob_edit = await client.patch(
        f"/api/v1/conversations/{group_id}/messages/{bob_msg_id}",
        headers=bob_headers,
        json={"body": "continuity edited"},
    )
    assert bob_edit.status_code == 200, bob_edit.text
    assert bob_edit.json()["body"] == "continuity edited"

    # Alice replies quoting Bob's message under one-way block
    alice_reply = await client.post(
        f"/api/v1/conversations/{group_id}/messages",
        headers=alice_headers,
        json={"body": "alice reply text", "quoted_message_id": bob_msg_id},
    )
    assert alice_reply.status_code == 201, alice_reply.text

    # Mutual block: Bob also blocks Alice
    assert (
        await client.put(
            f"/api/v1/blocks/{alice_id}",
            headers=bob_headers,
        )
    ).status_code == 200

    # Alice sends and deletes her own message under mutual block
    alice_del_msg = await client.post(
        f"/api/v1/conversations/{group_id}/messages",
        headers=alice_headers,
        json={"body": "to delete under mutual block"},
    )
    assert alice_del_msg.status_code == 201, alice_del_msg.text
    del_res = await client.delete(
        f"/api/v1/conversations/{group_id}/messages/{alice_del_msg.json()['id']}",
        headers=alice_headers,
    )
    assert del_res.status_code == 200, del_res.text
    assert del_res.json()["is_deleted"] is True

    # Both see each other's messages and can search inside the shared group
    for headers in (alice_headers, bob_headers):
        feed = await client.get(f"/api/v1/conversations/{group_id}/messages", headers=headers)
        assert feed.status_code == 200
        bodies = [item["body"] for item in feed.json()["items"]]
        assert "continuity edited" in bodies
        assert "alice reply text" in bodies

        search = await client.get(
            f"/api/v1/conversations/{group_id}/messages/search?q=continuity",
            headers=headers,
        )
        assert search.status_code == 200
        assert search.json()["total_matches"] == 1


def test_shared_group_live_ws_message_created_under_active_blocks(
    group_ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = group_ws_env
    alice = tc.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Alice",
            "username": "gwsblk_alice",
            "email": "gwsblk_alice@example.com",
            "password": "StrongPass123!",
        },
    ).json()
    bob = tc.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Bob",
            "username": "gwsblk_bob",
            "email": "gwsblk_bob@example.com",
            "password": "StrongPass123!",
        },
    ).json()
    alice_headers = {"Authorization": f"Bearer {alice['access_token']}"}
    bob_headers = {"Authorization": f"Bearer {bob['access_token']}"}

    create_res = tc.post(
        "/api/v1/conversations/groups",
        headers=alice_headers,
        json={"name": "WS Shared Block", "member_ids": [bob["user"]["id"]]},
    )
    assert create_res.status_code == 201
    group_id = create_res.json()["conversation"]["id"]

    # Mutual block active
    assert (
        tc.put(
            f"/api/v1/blocks/{bob['user']['id']}",
            headers=alice_headers,
        ).status_code
        == 200
    )
    assert (
        tc.put(
            f"/api/v1/blocks/{alice['user']['id']}",
            headers=bob_headers,
        ).status_code
        == 200
    )

    alice_ticket = tc.post("/api/v1/auth/ws-ticket", headers=alice_headers).json()["ticket"]
    bob_ticket = tc.post("/api/v1/auth/ws-ticket", headers=bob_headers).json()["ticket"]
    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_ticket}",
            headers={"origin": _ALLOWED_ORIGIN},
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_ticket}",
            headers={"origin": _ALLOWED_ORIGIN},
        ) as ws_bob,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"

        send_res = tc.post(
            f"/api/v1/conversations/{group_id}/messages",
            headers=bob_headers,
            json={"body": "live under mutual block"},
        )
        assert send_res.status_code == 201, send_res.text

        ev_alice = ws_alice.receive_json()
        ev_bob = ws_bob.receive_json()
        assert ev_alice["type"] == "message_created"
        assert ev_alice["payload"]["message"]["body"] == "live under mutual block"
        assert ev_bob["type"] == "message_created"
        assert ev_bob["payload"]["message"]["body"] == "live under mutual block"


@pytest.mark.asyncio
async def test_update_group_rename_description_noop_and_auth(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    admin_id, admin_headers = await _register_and_login(
        client,
        username="upd_admin",
        display_name="Elena",
        email="upd_admin@example.com",
    )
    member_id, member_headers = await _register_and_login(
        client,
        username="upd_member",
        display_name="Marco",
        email="upd_member@example.com",
    )
    _, outsider_headers = await _register_and_login(
        client,
        username="upd_outsider",
        display_name="Outsider",
        email="upd_outsider@example.com",
    )

    create_res = await client.post(
        "/api/v1/conversations/groups",
        headers=admin_headers,
        json={
            "name": "Study Group",
            "description": "Initial description",
            "member_ids": [member_id],
        },
    )
    assert create_res.status_code == 201, create_res.text
    group_id = create_res.json()["conversation"]["id"]
    initial_last_msg_at = create_res.json()["conversation"]["last_message_at"]

    # Also open a DM to verify PATCH /{dm_id}/group returns 404
    dm_res = await client.post(
        "/api/v1/conversations/dm",
        headers=admin_headers,
        json={"recipient_id": member_id},
    )
    assert dm_res.status_code == 201
    dm_id = dm_res.json()["conversation"]["id"]

    # Non-member, DM, and unknown ID return 404 conversation_unavailable
    for target_id, headers in [
        (group_id, outsider_headers),
        (dm_id, admin_headers),
        (str(uuid4()), admin_headers),
    ]:
        res = await client.patch(
            f"/api/v1/conversations/{target_id}/group",
            headers=headers,
            json={"name": "Blocked Rename"},
        )
        assert res.status_code == 404, res.text
        assert res.json()["error"]["code"] == "conversation_unavailable"

    # Regular Member gets 403 group_admin_required and values stay intact
    forbidden_res = await client.patch(
        f"/api/v1/conversations/{group_id}/group",
        headers=member_headers,
        json={"name": "Member Rename", "description": "Member desc"},
    )
    assert forbidden_res.status_code == 403, forbidden_res.text
    assert forbidden_res.json()["error"]["code"] == "group_admin_required"

    # 422 validation errors leave previous values intact
    for bad_payload in [
        {"name": "   "},
        {"name": "A" * 101},
        {"name": "Line\nBreak"},
        {"name": "Study Group", "description": "D" * 501},
        {"name": "Study Group", "description": "Bad\x00Desc"},
    ]:
        bad_res = await client.patch(
            f"/api/v1/conversations/{group_id}/group",
            headers=admin_headers,
            json=bad_payload,
        )
        assert bad_res.status_code == 422, bad_res.text

    # Confirm prior values are completely intact
    conv_check = await client.get(f"/api/v1/conversations/{group_id}", headers=admin_headers)
    assert conv_check.status_code == 200
    assert conv_check.json()["title"] == "Study Group"
    assert conv_check.json()["group_description"] == "Initial description"

    # Identical name and description -> no-op (0 notices)
    noop_res = await client.patch(
        f"/api/v1/conversations/{group_id}/group",
        headers=admin_headers,
        json={"name": "  Study Group  ", "description": "  Initial description  "},
    )
    assert noop_res.status_code == 200, noop_res.text
    noop_data = noop_res.json()
    assert noop_data["renamed"] is False
    assert noop_data["description_changed"] is False
    assert noop_data["system_notice"] is None

    # Description-only update: 0 notices, unchanged last_message_at
    desc_res = await client.patch(
        f"/api/v1/conversations/{group_id}/group",
        headers=admin_headers,
        json={"name": "Study Group", "description": "Line 1\nLine 2"},
    )
    assert desc_res.status_code == 200, desc_res.text
    desc_data = desc_res.json()
    assert desc_data["renamed"] is False
    assert desc_data["description_changed"] is True
    assert desc_data["system_notice"] is None
    assert desc_data["group"]["description"] == "Line 1\nLine 2"

    after_desc = await client.get(f"/api/v1/conversations/{group_id}", headers=member_headers)
    assert after_desc.status_code == 200
    assert after_desc.json()["group_description"] == "Line 1\nLine 2"
    assert after_desc.json()["last_message_at"] == initial_last_msg_at

    # Description clear to empty -> null, 0 notices, unchanged last_message_at
    clear_res = await client.patch(
        f"/api/v1/conversations/{group_id}/group",
        headers=admin_headers,
        json={"name": "Study Group", "description": "   "},
    )
    assert clear_res.status_code == 200, clear_res.text
    clear_data = clear_res.json()
    assert clear_data["renamed"] is False
    assert clear_data["description_changed"] is True
    assert clear_data["system_notice"] is None
    assert clear_data["group"]["description"] is None

    # Omitting description preserves existing description during rename
    await client.patch(
        f"/api/v1/conversations/{group_id}/group",
        headers=admin_headers,
        json={"name": "Study Group", "description": "Keep me"},
    )
    rename_res = await client.patch(
        f"/api/v1/conversations/{group_id}/group",
        headers=admin_headers,
        json={"name": "Algorithms Study"},
    )
    assert rename_res.status_code == 200, rename_res.text
    rename_data = rename_res.json()
    assert rename_data["renamed"] is True
    assert rename_data["description_changed"] is False
    assert rename_data["group"]["name"] == "Algorithms Study"
    assert rename_data["group"]["description"] == "Keep me"
    notice = rename_data["system_notice"]
    assert notice is not None
    assert notice["kind"] == "system_notice"
    assert notice["system_notice_type"] == "group_renamed"
    assert notice["sender_id"] == admin_id
    assert notice["body"] == "Elena renamed the group to Algorithms Study"

    # Member sees updated title, last_message_preview, and unread_count == 0
    member_conv = await client.get(f"/api/v1/conversations/{group_id}", headers=member_headers)
    assert member_conv.status_code == 200
    assert member_conv.json()["title"] == "Algorithms Study"
    assert (
        member_conv.json()["last_message_preview"] == "Elena renamed the group to Algorithms Study"
    )
    assert member_conv.json()["last_message_kind"] == "system_notice"
    assert member_conv.json()["unread_count"] == 0

    # Verify DB holds exactly 2 notices (group_created + group_renamed)
    notice_count = (
        await db_session.execute(
            text(
                "SELECT COUNT(*)::int FROM messages "
                "WHERE conversation_id = :cid AND kind = 'system_notice'"
            ),
            {"cid": group_id},
        )
    ).scalar_one()
    assert notice_count == 2


@pytest.mark.asyncio
async def test_update_group_rate_limit(client: httpx.AsyncClient) -> None:
    _, admin_headers = await _register_and_login(
        client,
        username="upd_rl_admin",
        display_name="Rate Admin",
        email="upd_rl_admin@example.com",
    )
    member_id, _ = await _register_and_login(
        client,
        username="upd_rl_member",
        display_name="Rate Member",
        email="upd_rl_member@example.com",
    )

    create_res = await client.post(
        "/api/v1/conversations/groups",
        headers=admin_headers,
        json={"name": "Rate Group", "member_ids": [member_id]},
    )
    assert create_res.status_code == 201
    group_id = create_res.json()["conversation"]["id"]

    for idx in range(GROUP_UPDATE_USER_RULE.max_attempts):
        res = await client.patch(
            f"/api/v1/conversations/{group_id}/group",
            headers=admin_headers,
            json={"name": f"Rate Group {idx}"},
        )
        assert res.status_code == 200, res.text

    limited = await client.patch(
        f"/api/v1/conversations/{group_id}/group",
        headers=admin_headers,
        json={"name": "Rate Group Blocked"},
    )
    assert limited.status_code == 429, limited.text
    assert limited.json()["error"]["code"] == "rate_limited"
    assert "Retry-After" in limited.headers


def test_update_group_websocket_events(
    group_ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = group_ws_env
    admin = tc.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Elena",
            "username": "updws_admin",
            "email": "updws_admin@example.com",
            "password": "StrongPass123!",
        },
    ).json()
    member = tc.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Marco",
            "username": "updws_member",
            "email": "updws_member@example.com",
            "password": "StrongPass123!",
        },
    ).json()
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    member_headers = {"Authorization": f"Bearer {member['access_token']}"}

    create_res = tc.post(
        "/api/v1/conversations/groups",
        headers=admin_headers,
        json={
            "name": "WS Initial",
            "description": "Old desc",
            "member_ids": [member["user"]["id"]],
        },
    )
    assert create_res.status_code == 201
    group_id = create_res.json()["conversation"]["id"]

    admin_ticket = tc.post("/api/v1/auth/ws-ticket", headers=admin_headers).json()["ticket"]
    member_ticket = tc.post("/api/v1/auth/ws-ticket", headers=member_headers).json()["ticket"]
    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={admin_ticket}",
            headers={"origin": _ALLOWED_ORIGIN},
        ) as ws_admin,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={member_ticket}",
            headers={"origin": _ALLOWED_ORIGIN},
        ) as ws_member,
    ):
        assert ws_admin.receive_json()["type"] == "connected"
        assert ws_member.receive_json()["type"] == "connected"

        # 1. Description-only update emits group_updated with action="description_updated"
        desc_res = tc.patch(
            f"/api/v1/conversations/{group_id}/group",
            headers=admin_headers,
            json={"name": "WS Initial", "description": "New desc"},
        )
        assert desc_res.status_code == 200, desc_res.text

        for ws in (ws_admin, ws_member):
            ev = ws.receive_json()
            assert ev["type"] == "group_updated"
            assert ev["payload"]["conversation_id"] == group_id
            assert ev["payload"]["action"] == "description_updated"
            assert ev["payload"]["group_name"] == "WS Initial"
            assert ev["payload"]["group_description"] == "New desc"
            assert ev["payload"]["system_notice"] is None

        # 2. Rename emits group_updated with action="renamed" and system_notice
        ren_res = tc.patch(
            f"/api/v1/conversations/{group_id}/group",
            headers=admin_headers,
            json={"name": "WS Renamed"},
        )
        assert ren_res.status_code == 200, ren_res.text

        for ws in (ws_admin, ws_member):
            ev = ws.receive_json()
            assert ev["type"] == "group_updated"
            assert ev["payload"]["conversation_id"] == group_id
            assert ev["payload"]["action"] == "renamed"
            assert ev["payload"]["group_name"] == "WS Renamed"
            assert ev["payload"]["group_description"] == "New desc"
            assert ev["payload"]["system_notice"] is not None
            assert ev["payload"]["system_notice"]["system_notice_type"] == "group_renamed"
            assert ev["payload"]["system_notice"]["body"] == "Elena renamed the group to WS Renamed"

        # 3. No-op emits zero WS events; verify by sending a message and reading it immediately
        noop_res = tc.patch(
            f"/api/v1/conversations/{group_id}/group",
            headers=admin_headers,
            json={"name": "WS Renamed", "description": "New desc"},
        )
        assert noop_res.status_code == 200
        send_res = tc.post(
            f"/api/v1/conversations/{group_id}/messages",
            headers=admin_headers,
            json={"body": "sentinel"},
        )
        assert send_res.status_code == 201
        for ws in (ws_admin, ws_member):
            ev = ws.receive_json()
            assert ev["type"] == "message_created"
            assert ev["payload"]["message"]["body"] == "sentinel"


@pytest.mark.asyncio
async def test_get_group_detail_sorting_live_profile_and_access_guards(
    client: httpx.AsyncClient,
) -> None:
    admin_id, admin_headers = await _register_and_login(
        client,
        username="DetAdmin",
        display_name="Zoe Admin",
        email="det_admin@example.com",
    )
    zara_id, _ = await _register_and_login(
        client,
        username="DetZara",
        display_name="Zara Member",
        email="det_zara@example.com",
    )
    alice_id, alice_headers = await _register_and_login(
        client,
        username="DetAlice",
        display_name="Alice Member",
        email="det_alice@example.com",
    )
    _, outsider_headers = await _register_and_login(
        client,
        username="DetOutsider",
        display_name="Outsider",
        email="det_outsider@example.com",
    )

    create_res = await client.post(
        "/api/v1/conversations/groups",
        headers=admin_headers,
        json={
            "name": "Details Group",
            "description": "Initial group details",
            "member_ids": [zara_id, alice_id],
        },
    )
    assert create_res.status_code == 201, create_res.text
    group_id = create_res.json()["conversation"]["id"]

    # Admin inspects group detail -> Admins first even though "Zoe" > "Alice"
    admin_detail = await client.get(
        f"/api/v1/conversations/{group_id}/group",
        headers=admin_headers,
    )
    assert admin_detail.status_code == 200, admin_detail.text
    body = admin_detail.json()
    assert body["id"] == group_id
    assert body["name"] == "Details Group"
    assert body["description"] == "Initial group details"
    assert body["active_member_count"] == 3
    assert body["max_members"] == 100
    assert body["viewer_role"] == "admin"
    assert [m["id"] for m in body["members"]] == [admin_id, alice_id, zara_id]
    assert [m["role"] for m in body["members"]] == ["admin", "member", "member"]

    # Regular member inspects group detail -> viewer_role="member"
    member_detail = await client.get(
        f"/api/v1/conversations/{group_id}/group",
        headers=alice_headers,
    )
    assert member_detail.status_code == 200, member_detail.text
    assert member_detail.json()["viewer_role"] == "member"

    # Live US-04 display_name update reflects immediately with immutable @username
    profile_res = await client.patch(
        "/api/v1/users/me",
        headers=alice_headers,
        json={"display_name": "Updated Alice"},
    )
    assert profile_res.status_code == 200, profile_res.text
    refreshed = await client.get(
        f"/api/v1/conversations/{group_id}/group",
        headers=admin_headers,
    )
    assert refreshed.status_code == 200
    members_after = refreshed.json()["members"]
    alice_entry = next(m for m in members_after if m["id"] == alice_id)
    assert alice_entry["display_name"] == "Updated Alice"
    assert alice_entry["username"] == "DetAlice"

    # Non-member receives 404 conversation_unavailable
    outsider_res = await client.get(
        f"/api/v1/conversations/{group_id}/group",
        headers=outsider_headers,
    )
    assert outsider_res.status_code == 404
    assert outsider_res.json()["error"]["code"] == "conversation_unavailable"
    assert outsider_res.json()["error"]["message"] == "That conversation is not available."

    # Non-existent and malformed IDs receive identical 404 conversation_unavailable
    missing_res = await client.get(
        f"/api/v1/conversations/{uuid4()}/group",
        headers=admin_headers,
    )
    assert missing_res.status_code == 404
    assert missing_res.json()["error"]["code"] == "conversation_unavailable"

    malformed_res = await client.get(
        "/api/v1/conversations/not-a-uuid/group",
        headers=admin_headers,
    )
    assert malformed_res.status_code == 404
    assert malformed_res.json()["error"]["code"] == "conversation_unavailable"

    # DM conversation ID receives 404 conversation_unavailable
    dm_res = await client.post(
        "/api/v1/conversations/dm",
        headers=admin_headers,
        json={"recipient_id": alice_id},
    )
    assert dm_res.status_code == 201
    dm_id = dm_res.json()["conversation"]["id"]
    dm_group_res = await client.get(
        f"/api/v1/conversations/{dm_id}/group",
        headers=admin_headers,
    )
    assert dm_group_res.status_code == 404
    assert dm_group_res.json()["error"]["code"] == "conversation_unavailable"

    # Unauthenticated request receives 401
    unauth_res = await client.get(f"/api/v1/conversations/{group_id}/group")
    assert unauth_res.status_code == 401


def test_inactive_member_receives_no_group_ws_events(
    group_ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
    migrated_database_url: str,
) -> None:
    import asyncio

    from sqlalchemy.ext.asyncio import create_async_engine

    _, tc, _ = group_ws_env
    admin = tc.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Admin",
            "username": "inact_admin",
            "email": "inact_admin@example.com",
            "password": "StrongPass123!",
        },
    ).json()
    former = tc.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Former",
            "username": "inact_former",
            "email": "inact_former@example.com",
            "password": "StrongPass123!",
        },
    ).json()
    newcomer = tc.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Newcomer",
            "username": "inact_new",
            "email": "inact_new@example.com",
            "password": "StrongPass123!",
        },
    ).json()
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    former_headers = {"Authorization": f"Bearer {former['access_token']}"}

    create_res = tc.post(
        "/api/v1/conversations/groups",
        headers=admin_headers,
        json={
            "name": "Active Scope Group",
            "member_ids": [former["user"]["id"]],
        },
    )
    assert create_res.status_code == 201
    group_id = create_res.json()["conversation"]["id"]

    # Simulate Sprint 7 departure: mark former member status='left'
    async def _mark_former_left() -> None:
        engine = create_async_engine(migrated_database_url)
        try:
            async with engine.begin() as conn:
                await conn.execute(
                    text(
                        """
                        UPDATE conversation_members
                        SET status = 'left', left_at = NOW()
                        WHERE conversation_id = :conv_id AND user_id = :user_id
                        """
                    ),
                    {"conv_id": group_id, "user_id": former["user"]["id"]},
                )
        finally:
            await engine.dispose()

    asyncio.run(_mark_former_left())

    # Former member gets 404 on GET /group in 008 (active members only)
    assert (
        tc.get(f"/api/v1/conversations/{group_id}/group", headers=former_headers).status_code == 404
    )

    admin_ticket = tc.post("/api/v1/auth/ws-ticket", headers=admin_headers).json()["ticket"]
    former_ticket = tc.post("/api/v1/auth/ws-ticket", headers=former_headers).json()["ticket"]
    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={admin_ticket}",
            headers={"origin": _ALLOWED_ORIGIN},
        ) as ws_admin,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={former_ticket}",
            headers={"origin": _ALLOWED_ORIGIN},
        ) as ws_former,
    ):
        assert ws_admin.receive_json()["type"] == "connected"
        assert ws_former.receive_json()["type"] == "connected"

        # 1. Rename
        assert (
            tc.patch(
                f"/api/v1/conversations/{group_id}/group",
                headers=admin_headers,
                json={"name": "Active Scope Renamed"},
            ).status_code
            == 200
        )
        assert ws_admin.receive_json()["type"] == "group_updated"

        # 2. Add member
        assert (
            tc.post(
                f"/api/v1/conversations/{group_id}/members",
                headers=admin_headers,
                json={"user_ids": [newcomer["user"]["id"]]},
            ).status_code
            == 200
        )
        assert ws_admin.receive_json()["type"] == "group_members_added"

        # 3. Send message
        assert (
            tc.post(
                f"/api/v1/conversations/{group_id}/messages",
                headers=admin_headers,
                json={"body": "post-departure message"},
            ).status_code
            == 201
        )
        assert ws_admin.receive_json()["type"] == "message_created"

        # Trigger a DM from admin to former as a sentinel so we prove former received 0 group events
        dm_res = tc.post(
            "/api/v1/conversations/dm",
            headers=admin_headers,
            json={"recipient_id": former["user"]["id"]},
        )
        assert dm_res.status_code == 201
        dm_id = dm_res.json()["conversation"]["id"]
        assert (
            tc.post(
                f"/api/v1/conversations/{dm_id}/messages",
                headers=admin_headers,
                json={"body": "sentinel dm"},
            ).status_code
            == 201
        )
        sentinel = ws_former.receive_json()
        assert sentinel["type"] == "message_created"
        assert sentinel["payload"]["message"]["conversation_id"] == dm_id
        assert sentinel["payload"]["message"]["body"] == "sentinel dm"
