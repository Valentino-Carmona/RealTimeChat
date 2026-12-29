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
from app.core.rate_limit import GROUP_CREATE_USER_RULE, InMemoryRateLimiter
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
        assert ev_alice["payload"]["system_notice"]["body"] == "Elena created the group"

        assert ev_bob["v"] == 1
        assert ev_bob["type"] == "group_created"
        assert ev_bob["payload"]["conversation"]["id"] == created_id
        assert ev_bob["payload"]["conversation"]["viewer_role"] == "member"
        assert ev_bob["payload"]["system_notice"]["body"] == "Elena created the group"
