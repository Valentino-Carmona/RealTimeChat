from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.config import Settings
from app.core.rate_limit import (
    CONVERSATION_CLEAR_USER_RULE,
    CONVERSATION_HIDE_USER_RULE,
    InMemoryRateLimiter,
)
from app.main import create_app
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender
from app.modules.realtime.infrastructure.ticket_store import InMemoryWsTicketStore

ALLOWED_ORIGIN = "http://localhost:5173"
_ADDITIVE_010_EVENTS = frozenset({"presence_updated", "message_receipt_updated"})


def _receive_event(ws: Any) -> dict[str, Any]:
    while True:
        event: dict[str, Any] = ws.receive_json()
        if event.get("type") not in _ADDITIVE_010_EVENTS:
            return event


TRUNCATE_SQL = (
    "TRUNCATE TABLE messages, conversation_members, conversations, "
    "password_reset_tokens, device_sessions, users "
    "RESTART IDENTITY CASCADE"
)


async def _register_user(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    *,
    display_name: str,
    username: str,
    email: str,
    password: str = "ValidPass123!",
) -> dict[str, Any]:
    fake_email_sender.clear()
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "display_name": display_name,
            "username": username,
            "email": email,
            "password": password,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()  # type: ignore[no-any-return]


def _auth_headers(auth_payload: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {auth_payload['access_token']}"}


def _user_id(auth_payload: dict[str, Any]) -> str:
    return str(auth_payload["user"]["id"])


async def _open_dm(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    recipient_id: str,
) -> dict[str, Any]:
    resp = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": recipient_id},
        headers=headers,
    )
    assert resp.status_code in (200, 201), resp.text
    return resp.json()["conversation"]  # type: ignore[no-any-return]


async def _send_message(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    conversation_id: str,
    body: str,
) -> dict[str, Any]:
    resp = await client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"body": body},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()  # type: ignore[no-any-return]


async def _truncate_db(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.execute(text(TRUNCATE_SQL))


def _call_portal(tc: TestClient, func: Any, *args: Any) -> Any:
    assert tc.portal is not None
    return tc.portal.call(func, *args)


def _issue_ticket(tc: TestClient, access_token: str) -> str:
    resp = tc.post("/api/v1/auth/ws-ticket", headers={"Authorization": f"Bearer {access_token}"})
    assert resp.status_code == 200, resp.text
    return str(resp.json()["ticket"])


def _sync_register(
    tc: TestClient,
    *,
    display_name: str,
    username: str,
    email: str,
    password: str = "ValidPass123!",
) -> dict[str, Any]:
    resp = tc.post(
        "/api/v1/auth/register",
        json={
            "display_name": display_name,
            "username": username,
            "email": email,
            "password": password,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()  # type: ignore[no-any-return]


@pytest.fixture
def ws_env(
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
        _call_portal(tc, _truncate_db, application.state.db_engine)
        try:
            yield application, tc, limiter
        finally:
            _call_portal(tc, _truncate_db, application.state.db_engine)
            email_sender.clear()
            limiter.reset_all()


@pytest.mark.asyncio
async def test_clear_dm_isolates_partner_resets_unread_and_preserves_sidebar_position(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_clear_1",
        email="alice_clear_1@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob",
        username="bob_clear_1",
        email="bob_clear_1@example.com",
    )
    carol = await _register_user(
        client,
        fake_email_sender,
        display_name="Carol",
        username="carol_clear_1",
        email="carol_clear_1@example.com",
    )
    alice_h = _auth_headers(alice)
    bob_h = _auth_headers(bob)
    carol_h = _auth_headers(carol)

    dm_ab = await _open_dm(client, alice_h, _user_id(bob))
    dm_ac = await _open_dm(client, alice_h, _user_id(carol))
    conv_ab_id = str(dm_ab["id"])
    conv_ac_id = str(dm_ac["id"])

    # Bob sends 3 unread messages to Alice; Alice sends 1 to Carol afterwards so AC is newer.
    for i in range(1, 4):
        await _send_message(client, bob_h, conv_ab_id, f"Bob msg {i}")
    await _send_message(client, carol_h, conv_ac_id, "Carol latest")

    # Capture Alice's sidebar order & activity timestamp for AB before Clear.
    before_list = await client.get("/api/v1/conversations", headers=alice_h)
    assert before_list.status_code == 200
    before_items = before_list.json()["items"]
    assert [item["id"] for item in before_items] == [conv_ac_id, conv_ab_id]
    ab_before = before_items[1]
    assert ab_before["unread_count"] == 3
    assert ab_before["last_message_preview"] == "Bob msg 3"
    assert ab_before["is_hidden"] is False

    # Alice clears DM(A, B).
    clear_resp = await client.post(f"/api/v1/conversations/{conv_ab_id}/clear", headers=alice_h)
    assert clear_resp.status_code == 200, clear_resp.text
    clear_data = clear_resp.json()
    assert clear_data["conversation_id"] == conv_ab_id
    assert clear_data["cleared_before_seq"] == 3
    assert clear_data["last_read_seq"] == 3
    assert clear_data["unread_count"] == 0
    assert clear_data["cleared_at"].endswith("Z")

    # Alice's sidebar keeps AB at its existing position and timestamp with blank preview & 0 unread.
    after_list = await client.get("/api/v1/conversations", headers=alice_h)
    assert after_list.status_code == 200
    after_items = after_list.json()["items"]
    assert [item["id"] for item in after_items] == [conv_ac_id, conv_ab_id]
    ab_after = after_items[1]
    assert ab_after["last_message_preview"] is None
    assert ab_after["last_message_sender_id"] is None
    assert ab_after["unread_count"] == 0
    assert ab_after["first_unread_seq"] is None
    assert ab_after["last_read_seq"] == 3
    assert ab_after["effective_activity_at"] == ab_before["effective_activity_at"]
    assert ab_after["last_message_at"] == ab_before["last_message_at"]
    assert ab_after["is_hidden"] is False

    # Unread filter excludes cleared AB for Alice.
    unread_list = await client.get("/api/v1/conversations?filter=unread", headers=alice_h)
    assert unread_list.status_code == 200
    assert [item["id"] for item in unread_list.json()["items"]] == [conv_ac_id]

    # Combined search shows blank preview & 0 unread for cleared AB on Alice's side.
    search_resp = await client.get("/api/v1/search?q=Bob", headers=alice_h)
    assert search_resp.status_code == 200
    search_convs = search_resp.json()["conversations"]
    assert len(search_convs) == 1
    assert search_convs[0]["id"] == conv_ab_id
    assert search_convs[0]["last_message_preview"] is None
    assert search_convs[0]["unread_count"] == 0

    # Alice's read endpoint stays at 0 unread & None first_unread_seq.
    read_resp = await client.post(
        f"/api/v1/conversations/{conv_ab_id}/read",
        json={},
        headers=alice_h,
    )
    assert read_resp.status_code == 200
    assert read_resp.json()["unread_count"] == 0
    assert read_resp.json()["first_unread_seq"] is None

    # Bob's conversation view, sidebar preview, and messages are 100% untouched.
    bob_detail = await client.get(f"/api/v1/conversations/{conv_ab_id}", headers=bob_h)
    assert bob_detail.status_code == 200
    assert bob_detail.json()["last_message_preview"] == "Bob msg 3"
    assert bob_detail.json()["is_hidden"] is False

    bob_msgs = await client.get(f"/api/v1/conversations/{conv_ab_id}/messages", headers=bob_h)
    assert bob_msgs.status_code == 200
    assert [m["body"] for m in bob_msgs.json()["items"]] == ["Bob msg 1", "Bob msg 2", "Bob msg 3"]

    # Clearing again is idempotent and monotonic.
    row_before = (
        await db_session.execute(
            text(
                "SELECT cleared_at, cleared_before_seq FROM conversation_members "
                "WHERE conversation_id = :cid AND user_id = :uid"
            ),
            {"cid": UUID(conv_ab_id), "uid": UUID(_user_id(alice))},
        )
    ).one()
    clear_again = await client.post(f"/api/v1/conversations/{conv_ab_id}/clear", headers=alice_h)
    assert clear_again.status_code == 200
    row_after = (
        await db_session.execute(
            text(
                "SELECT cleared_at, cleared_before_seq FROM conversation_members "
                "WHERE conversation_id = :cid AND user_id = :uid"
            ),
            {"cid": UUID(conv_ab_id), "uid": UUID(_user_id(alice))},
        )
    ).one()
    assert row_after.cleared_at >= row_before.cleared_at
    assert row_after.cleared_before_seq >= row_before.cleared_before_seq


@pytest.mark.asyncio
async def test_clear_empty_dm_is_idempotent_and_uses_zero_seq(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_empty_clr",
        email="alice_empty_clr@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob",
        username="bob_empty_clr",
        email="bob_empty_clr@example.com",
    )
    alice_h = _auth_headers(alice)
    dm = await _open_dm(client, alice_h, _user_id(bob))
    conv_id = str(dm["id"])

    resp1 = await client.post(f"/api/v1/conversations/{conv_id}/clear", headers=alice_h)
    assert resp1.status_code == 200, resp1.text
    d1 = resp1.json()
    assert d1["cleared_before_seq"] == 0
    assert d1["last_read_seq"] is None
    assert d1["unread_count"] == 0

    resp2 = await client.post(f"/api/v1/conversations/{conv_id}/clear", headers=alice_h)
    assert resp2.status_code == 200, resp2.text
    d2 = resp2.json()
    assert d2["cleared_before_seq"] == 0
    assert d2["unread_count"] == 0


@pytest.mark.asyncio
async def test_clear_dm_auth_not_found_and_rate_limit(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_clr_auth",
        email="alice_clr_auth@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob",
        username="bob_clr_auth",
        email="bob_clr_auth@example.com",
    )
    charlie = await _register_user(
        client,
        fake_email_sender,
        display_name="Charlie",
        username="charlie_clr_auth",
        email="charlie_clr_auth@example.com",
    )
    alice_h = _auth_headers(alice)
    charlie_h = _auth_headers(charlie)
    dm = await _open_dm(client, alice_h, _user_id(bob))
    conv_id = str(dm["id"])

    # Unauthenticated -> 401
    unauth = await client.post(f"/api/v1/conversations/{conv_id}/clear")
    assert unauth.status_code == 401

    # Non-participant, missing UUID, and malformed UUID -> identical 404 conversation_unavailable
    for bad_id, hdrs in [
        (conv_id, charlie_h),
        (str(uuid4()), alice_h),
        ("not-a-uuid", alice_h),
    ]:
        r = await client.post(f"/api/v1/conversations/{bad_id}/clear", headers=hdrs)
        assert r.status_code == 404, r.text
        assert r.json()["error"]["code"] == "conversation_unavailable"

    # Rate limit: 10 / 60s per user (use Bob who has zero prior /clear calls in this test)
    for _ in range(CONVERSATION_CLEAR_USER_RULE.max_attempts):
        ok = await client.post(f"/api/v1/conversations/{conv_id}/clear", headers=_auth_headers(bob))
        assert ok.status_code == 200, ok.text
    throttled = await client.post(
        f"/api/v1/conversations/{conv_id}/clear", headers=_auth_headers(bob)
    )
    assert throttled.status_code == 429, throttled.text
    assert throttled.json()["error"]["code"] == "rate_limited"
    assert int(throttled.headers.get("retry-after", "0")) >= 1

    # Revoked session -> 401
    logout_resp = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": bob["refresh_token"]},
        headers=_auth_headers(bob),
    )
    assert logout_resp.status_code in (200, 204)
    revoked = await client.post(
        f"/api/v1/conversations/{conv_id}/clear", headers=_auth_headers(bob)
    )
    assert revoked.status_code == 401


@pytest.mark.asyncio
async def test_clear_dm_deterministic_tie_breaking_same_timestamp(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_clr_tie",
        email="alice_clr_tie@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob",
        username="bob_clr_tie",
        email="bob_clr_tie@example.com",
    )
    alice_h = _auth_headers(alice)
    bob_h = _auth_headers(bob)
    dm = await _open_dm(client, alice_h, _user_id(bob))
    conv_id = str(dm["id"])

    m1 = await _send_message(client, bob_h, conv_id, "Before cutoff")
    m2 = await _send_message(client, bob_h, conv_id, "After cutoff same ts")
    same_ts = datetime.now(UTC) + timedelta(seconds=2)

    await db_session.execute(
        text("UPDATE messages SET created_at = :ts WHERE id IN (:id1, :id2)"),
        {"ts": same_ts, "id1": UUID(m1["id"]), "id2": UUID(m2["id"])},
    )
    await db_session.execute(
        text(
            "UPDATE conversation_members "
            "SET cleared_at = :ts, cleared_before_seq = :seq "
            "WHERE conversation_id = :cid AND user_id = :uid"
        ),
        {
            "ts": same_ts,
            "seq": int(m1["seq"]),
            "cid": UUID(conv_id),
            "uid": UUID(_user_id(alice)),
        },
    )
    await db_session.commit()

    detail = await client.get(f"/api/v1/conversations/{conv_id}", headers=alice_h)
    assert detail.status_code == 200
    assert detail.json()["last_message_preview"] == "After cutoff same ts"
    assert detail.json()["unread_count"] == 1
    assert detail.json()["first_unread_seq"] == m2["seq"]


def test_clear_dm_broadcasts_dm_cleared_only_to_acting_user(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = ws_env
    alice = _sync_register(
        tc,
        display_name="Alice",
        username="alice_ws_clr",
        email="alice_ws_clr@example.com",
    )
    bob = _sync_register(
        tc,
        display_name="Bob",
        username="bob_ws_clr",
        email="bob_ws_clr@example.com",
    )
    alice_h = {"Authorization": f"Bearer {alice['access_token']}"}
    bob_h = {"Authorization": f"Bearer {bob['access_token']}"}

    dm_resp = tc.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": bob["user"]["id"]},
        headers=alice_h,
    )
    assert dm_resp.status_code == 201
    conv_id = str(dm_resp.json()["conversation"]["id"])

    msg_resp = tc.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "Hello Alice"},
        headers=bob_h,
    )
    assert msg_resp.status_code == 201

    alice_ticket = _issue_ticket(tc, alice["access_token"])
    bob_ticket = _issue_ticket(tc, bob["access_token"])

    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_ticket}",
            headers={"origin": ALLOWED_ORIGIN},
        ) as alice_ws,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_ticket}",
            headers={"origin": ALLOWED_ORIGIN},
        ) as bob_ws,
    ):
        assert alice_ws.receive_json()["type"] == "connected"
        assert bob_ws.receive_json()["type"] == "connected"

        clear_resp = tc.post(f"/api/v1/conversations/{conv_id}/clear", headers=alice_h)
        assert clear_resp.status_code == 200, clear_resp.text

        alice_evt = _receive_event(alice_ws)
        assert alice_evt["v"] == 1
        assert alice_evt["type"] == "dm_cleared"
        assert alice_evt["payload"]["conversation_id"] == conv_id
        assert alice_evt["payload"]["cleared_before_seq"] == 1
        assert alice_evt["payload"]["last_read_seq"] == 1
        assert alice_evt["payload"]["unread_count"] == 0

        # Send ping on Bob's socket; pong arrives first confirming no dm_cleared leaked to Bob.
        bob_ws.send_json({"v": 1, "type": "ping"})
        bob_evt = _receive_event(bob_ws)
        assert bob_evt["type"] == "pong"


@pytest.mark.asyncio
async def test_messages_endpoint_enforces_clear_cutoff_pagination_and_fresh_messages(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_msg_cut",
        email="alice_msg_cut@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob",
        username="bob_msg_cut",
        email="bob_msg_cut@example.com",
    )
    alice_h = _auth_headers(alice)
    bob_h = _auth_headers(bob)
    dm = await _open_dm(client, alice_h, _user_id(bob))
    conv_id = str(dm["id"])

    # Exchange 10 messages so pagination has a real pre-clear cursor.
    for i in range(1, 11):
        sender_h = alice_h if i % 2 == 1 else bob_h
        await _send_message(client, sender_h, conv_id, f"Old message {i}")

    pre_clear_page = await client.get(
        f"/api/v1/conversations/{conv_id}/messages?limit=5",
        headers=alice_h,
    )
    assert pre_clear_page.status_code == 200
    pre_clear_body = pre_clear_page.json()
    assert pre_clear_body["has_more"] is True
    stale_before_cursor = pre_clear_body["next_cursor"]
    assert stale_before_cursor is not None

    # Alice clears the DM.
    clear_resp = await client.post(f"/api/v1/conversations/{conv_id}/clear", headers=alice_h)
    assert clear_resp.status_code == 200

    # Initial load for Alice is completely empty.
    alice_after = await client.get(
        f"/api/v1/conversations/{conv_id}/messages?limit=50",
        headers=alice_h,
    )
    assert alice_after.status_code == 200
    assert alice_after.json() == {"items": [], "has_more": False, "next_cursor": None}

    # Stale pre-clear pagination cursor still returns zero pre-clear messages for Alice.
    alice_stale_page = await client.get(
        f"/api/v1/conversations/{conv_id}/messages?limit=50&before={stale_before_cursor}",
        headers=alice_h,
    )
    assert alice_stale_page.status_code == 200
    assert alice_stale_page.json() == {"items": [], "has_more": False, "next_cursor": None}

    # Bob still sees all 10 messages.
    bob_all = await client.get(
        f"/api/v1/conversations/{conv_id}/messages?limit=50",
        headers=bob_h,
    )
    assert bob_all.status_code == 200
    assert len(bob_all.json()["items"]) == 10

    # Sign out Alice and sign in again to verify durability.
    await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": alice["refresh_token"]},
        headers=alice_h,
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "alice_msg_cut", "password": "ValidPass123!"},
    )
    assert login_resp.status_code == 200, login_resp.text
    alice_h2 = _auth_headers(login_resp.json())

    alice_relogin = await client.get(
        f"/api/v1/conversations/{conv_id}/messages?limit=50",
        headers=alice_h2,
    )
    assert alice_relogin.status_code == 200
    assert alice_relogin.json() == {"items": [], "has_more": False, "next_cursor": None}

    # Fresh messages from Alice and Bob appear as the very first messages on Alice's side
    # while continuing the full thread on Bob's side.
    await _send_message(client, alice_h2, conv_id, "Fresh 1 from Alice")
    await _send_message(client, bob_h, conv_id, "Fresh 2 from Bob")

    alice_fresh = await client.get(
        f"/api/v1/conversations/{conv_id}/messages?limit=50",
        headers=alice_h2,
    )
    assert alice_fresh.status_code == 200
    assert [m["body"] for m in alice_fresh.json()["items"]] == [
        "Fresh 1 from Alice",
        "Fresh 2 from Bob",
    ]
    assert alice_fresh.json()["has_more"] is False

    bob_continued = await client.get(
        f"/api/v1/conversations/{conv_id}/messages?limit=50",
        headers=bob_h,
    )
    assert bob_continued.status_code == 200
    bob_bodies = [m["body"] for m in bob_continued.json()["items"]]
    assert len(bob_bodies) == 12
    assert bob_bodies[-2:] == ["Fresh 1 from Alice", "Fresh 2 from Bob"]

    # Simulate a future cleared_at (clock skew) and verify a newly sent message is still visible
    # because create_message_and_touch_conversation clamps effective_created_at under lock.
    future_cutoff = datetime.now(UTC) + timedelta(seconds=30)
    await db_session.execute(
        text(
            "UPDATE conversation_members SET cleared_at = :ts, cleared_before_seq = 12 "
            "WHERE conversation_id = :cid AND user_id = :uid"
        ),
        {"ts": future_cutoff, "cid": UUID(conv_id), "uid": UUID(_user_id(alice))},
    )
    await db_session.commit()

    await _send_message(client, bob_h, conv_id, "Post-skew fresh message")
    alice_post_skew = await client.get(
        f"/api/v1/conversations/{conv_id}/messages?limit=50",
        headers=alice_h2,
    )
    assert alice_post_skew.status_code == 200
    assert [m["body"] for m in alice_post_skew.json()["items"]] == ["Post-skew fresh message"]


@pytest.mark.asyncio
async def test_hide_dm_excludes_from_sidebar_and_search_preserves_unread_and_partner(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_hide_1",
        email="alice_hide_1@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob",
        username="bob_hide_1",
        email="bob_hide_1@example.com",
    )
    carol = await _register_user(
        client,
        fake_email_sender,
        display_name="Carol",
        username="carol_hide_1",
        email="carol_hide_1@example.com",
    )
    alice_h = _auth_headers(alice)
    bob_h = _auth_headers(bob)
    carol_h = _auth_headers(carol)

    dm_ab = await _open_dm(client, alice_h, _user_id(bob))
    dm_ac = await _open_dm(client, alice_h, _user_id(carol))
    conv_ab_id = str(dm_ab["id"])
    conv_ac_id = str(dm_ac["id"])

    # Bob sends 3 unread messages to Alice.
    for i in range(1, 4):
        await _send_message(client, bob_h, conv_ab_id, f"Unread {i}")
    await _send_message(client, carol_h, conv_ac_id, "Carol ping")

    # Alice hides DM(A, B).
    hide_resp = await client.post(f"/api/v1/conversations/{conv_ab_id}/hide", headers=alice_h)
    assert hide_resp.status_code == 200, hide_resp.text
    assert hide_resp.json() == {"conversation_id": conv_ab_id, "is_hidden": True}

    # Idempotent retry succeeds cleanly.
    hide_again = await client.post(f"/api/v1/conversations/{conv_ab_id}/hide", headers=alice_h)
    assert hide_again.status_code == 200, hide_again.text
    assert hide_again.json() == {"conversation_id": conv_ab_id, "is_hidden": True}

    # Excluded from all sidebar filters for Alice.
    for flt in ("all", "dm", "groups", "unread"):
        list_resp = await client.get(f"/api/v1/conversations?filter={flt}", headers=alice_h)
        assert list_resp.status_code == 200
        ids = [item["id"] for item in list_resp.json()["items"]]
        assert conv_ab_id not in ids

    # GET detail returns is_hidden: true side-effect-free (does not un-hide).
    detail = await client.get(f"/api/v1/conversations/{conv_ab_id}", headers=alice_h)
    assert detail.status_code == 200
    assert detail.json()["is_hidden"] is True
    assert detail.json()["unread_count"] == 3
    list_after_detail = await client.get("/api/v1/conversations?filter=all", headers=alice_h)
    assert conv_ab_id not in [item["id"] for item in list_after_detail.json()["items"]]

    # Combined search excludes hidden DM from conversations but keeps Bob in users (People).
    search_resp = await client.get("/api/v1/search?q=Bob", headers=alice_h)
    assert search_resp.status_code == 200
    assert search_resp.json()["conversations"] == []
    assert [u["id"] for u in search_resp.json()["users"]] == [_user_id(bob)]

    # Partner Bob's sidebar, preview, and messages are 100% untouched.
    bob_list = await client.get("/api/v1/conversations?filter=all", headers=bob_h)
    assert bob_list.status_code == 200
    assert [item["id"] for item in bob_list.json()["items"]] == [conv_ab_id]
    assert bob_list.json()["items"][0]["is_hidden"] is False
    assert bob_list.json()["items"][0]["last_message_preview"] == "Unread 3"

    # Reopening via POST /api/v1/conversations/dm reopens the exact thread with 0 duplicates
    # and preserves unread_count == 3 and all 3 messages.
    reopen_resp = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": _user_id(bob)},
        headers=alice_h,
    )
    assert reopen_resp.status_code == 200, reopen_resp.text
    reopened = reopen_resp.json()["conversation"]
    assert reopened["id"] == conv_ab_id
    assert reopened["is_hidden"] is False
    assert reopened["unread_count"] == 3
    assert reopen_resp.json()["created"] is False

    # Now hide again and verify incoming message from Bob reappears at top with unread 4.
    hide_2 = await client.post(f"/api/v1/conversations/{conv_ab_id}/hide", headers=alice_h)
    assert hide_2.status_code == 200
    await _send_message(client, bob_h, conv_ab_id, "Unread 4 incoming")

    after_incoming = await client.get("/api/v1/conversations?filter=all", headers=alice_h)
    assert after_incoming.status_code == 200
    items = after_incoming.json()["items"]
    assert items[0]["id"] == conv_ab_id
    assert items[0]["is_hidden"] is False
    assert items[0]["last_message_preview"] == "Unread 4 incoming"
    assert items[0]["unread_count"] == 4

    # Only 1 DM exists between Alice and Bob in PostgreSQL.
    conv_count = (
        await db_session.execute(
            text("SELECT COUNT(*) FROM conversations WHERE type = 'dm' AND id = :cid"),
            {"cid": UUID(conv_ab_id)},
        )
    ).scalar_one()
    assert conv_count == 1


@pytest.mark.asyncio
async def test_hide_cleared_dm_then_reopen_preserves_clear_cutoff(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_clr_hide",
        email="alice_clr_hide@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob",
        username="bob_clr_hide",
        email="bob_clr_hide@example.com",
    )
    alice_h = _auth_headers(alice)
    bob_h = _auth_headers(bob)
    dm = await _open_dm(client, alice_h, _user_id(bob))
    conv_id = str(dm["id"])

    await _send_message(client, bob_h, conv_id, "Secret before clear")
    clear_resp = await client.post(f"/api/v1/conversations/{conv_id}/clear", headers=alice_h)
    assert clear_resp.status_code == 200
    hide_resp = await client.post(f"/api/v1/conversations/{conv_id}/hide", headers=alice_h)
    assert hide_resp.status_code == 200

    reopen_resp = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": _user_id(bob)},
        headers=alice_h,
    )
    assert reopen_resp.status_code == 200
    assert reopen_resp.json()["conversation"]["id"] == conv_id
    assert reopen_resp.json()["conversation"]["is_hidden"] is False
    assert reopen_resp.json()["conversation"]["last_message_preview"] is None
    assert reopen_resp.json()["conversation"]["unread_count"] == 0

    msgs = await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=alice_h)
    assert msgs.status_code == 200
    assert msgs.json() == {"items": [], "has_more": False, "next_cursor": None}


@pytest.mark.asyncio
async def test_hide_dm_auth_not_found_and_rate_limit(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_hide_auth",
        email="alice_hide_auth@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob",
        username="bob_hide_auth",
        email="bob_hide_auth@example.com",
    )
    charlie = await _register_user(
        client,
        fake_email_sender,
        display_name="Charlie",
        username="charlie_hide_auth",
        email="charlie_hide_auth@example.com",
    )
    alice_h = _auth_headers(alice)
    bob_h = _auth_headers(bob)
    charlie_h = _auth_headers(charlie)
    dm = await _open_dm(client, alice_h, _user_id(bob))
    conv_id = str(dm["id"])

    # Unauthenticated -> 401
    unauth = await client.post(f"/api/v1/conversations/{conv_id}/hide")
    assert unauth.status_code == 401

    # Non-participant, missing UUID, and malformed UUID -> identical 404 conversation_unavailable
    for bad_id, hdrs in [
        (conv_id, charlie_h),
        (str(uuid4()), alice_h),
        ("not-a-uuid", alice_h),
    ]:
        r = await client.post(f"/api/v1/conversations/{bad_id}/hide", headers=hdrs)
        assert r.status_code == 404, r.text
        assert r.json()["error"]["code"] == "conversation_unavailable"

    # Rate limit: 30 / 60s per user
    for _ in range(CONVERSATION_HIDE_USER_RULE.max_attempts):
        ok = await client.post(f"/api/v1/conversations/{conv_id}/hide", headers=bob_h)
        assert ok.status_code == 200, ok.text
    throttled = await client.post(f"/api/v1/conversations/{conv_id}/hide", headers=bob_h)
    assert throttled.status_code == 429, throttled.text
    assert throttled.json()["error"]["code"] == "rate_limited"
    assert int(throttled.headers.get("retry-after", "0")) >= 1

    # Revoked session -> 401
    logout_resp = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": bob["refresh_token"]},
        headers=bob_h,
    )
    assert logout_resp.status_code in (200, 204)
    revoked = await client.post(f"/api/v1/conversations/{conv_id}/hide", headers=bob_h)
    assert revoked.status_code == 401


def test_hide_and_unhide_ws_events_isolated_and_incoming_message_unhides(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = ws_env
    alice = _sync_register(
        tc,
        display_name="Alice",
        username="alice_ws_hide",
        email="alice_ws_hide@example.com",
    )
    bob = _sync_register(
        tc,
        display_name="Bob",
        username="bob_ws_hide",
        email="bob_ws_hide@example.com",
    )
    alice_h = {"Authorization": f"Bearer {alice['access_token']}"}
    bob_h = {"Authorization": f"Bearer {bob['access_token']}"}

    dm_resp = tc.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": bob["user"]["id"]},
        headers=alice_h,
    )
    assert dm_resp.status_code == 201
    conv_id = str(dm_resp.json()["conversation"]["id"])

    msg_resp = tc.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "Before hide"},
        headers=bob_h,
    )
    assert msg_resp.status_code == 201

    alice_ticket = _issue_ticket(tc, alice["access_token"])
    bob_ticket = _issue_ticket(tc, bob["access_token"])

    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_ticket}",
            headers={"origin": ALLOWED_ORIGIN},
        ) as alice_ws,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_ticket}",
            headers={"origin": ALLOWED_ORIGIN},
        ) as bob_ws,
    ):
        assert alice_ws.receive_json()["type"] == "connected"
        assert bob_ws.receive_json()["type"] == "connected"

        # 1. Hide emits dm_hidden strictly to Alice.
        hide_resp = tc.post(f"/api/v1/conversations/{conv_id}/hide", headers=alice_h)
        assert hide_resp.status_code == 200, hide_resp.text
        alice_hidden = _receive_event(alice_ws)
        assert alice_hidden["v"] == 1
        assert alice_hidden["type"] == "dm_hidden"
        assert alice_hidden["payload"] == {"conversation_id": conv_id}

        bob_ws.send_json({"v": 1, "type": "ping"})
        assert _receive_event(bob_ws)["type"] == "pong"

        # 2. Reopening via POST /api/v1/conversations/dm emits dm_unhidden strictly to Alice.
        reopen_resp = tc.post(
            "/api/v1/conversations/dm",
            json={"recipient_id": bob["user"]["id"]},
            headers=alice_h,
        )
        assert reopen_resp.status_code == 200, reopen_resp.text
        alice_unhidden = _receive_event(alice_ws)
        assert alice_unhidden["v"] == 1
        assert alice_unhidden["type"] == "dm_unhidden"
        assert alice_unhidden["payload"]["conversation"]["id"] == conv_id
        assert alice_unhidden["payload"]["conversation"]["unread_count"] == 1

        bob_ws.send_json({"v": 1, "type": "ping"})
        assert _receive_event(bob_ws)["type"] == "pong"

        # 3. Hide again, then Bob sends a message -> Alice gets message_created with unread 2.
        hide_resp2 = tc.post(f"/api/v1/conversations/{conv_id}/hide", headers=alice_h)
        assert hide_resp2.status_code == 200
        assert _receive_event(alice_ws)["type"] == "dm_hidden"

        msg2_resp = tc.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"body": "Wake up hidden DM"},
            headers=bob_h,
        )
        assert msg2_resp.status_code == 201
        alice_msg_evt = _receive_event(alice_ws)
        assert alice_msg_evt["type"] == "message_created"
        assert alice_msg_evt["payload"]["conversation"]["id"] == conv_id
        assert alice_msg_evt["payload"]["conversation"]["unread_count"] == 2
        assert alice_msg_evt["payload"]["conversation"]["last_message_preview"] == (
            "Wake up hidden DM"
        )
