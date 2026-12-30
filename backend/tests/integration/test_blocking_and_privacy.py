from __future__ import annotations

from collections.abc import Generator
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.config import Settings
from app.core.rate_limit import USER_BLOCK_USER_RULE, USER_UNBLOCK_USER_RULE, InMemoryRateLimiter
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
    "TRUNCATE TABLE user_blocks, messages, conversation_members, conversations, "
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
async def test_put_block_persists_idempotently_and_preserves_history_unread_hidden(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="Alice_One",
        email="alice@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob",
        username="Bob_Two",
        email="bob@example.com",
    )
    alice_headers = _auth_headers(alice)
    bob_headers = _auth_headers(bob)
    bob_id = _user_id(bob)

    dm = await _open_dm(client, alice_headers, bob_id)
    conv_id = dm["id"]
    await _send_message(client, bob_headers, conv_id, "Hello before block")

    # Alice hides the DM while it still has 1 unread message from Bob
    hide_resp = await client.post(f"/api/v1/conversations/{conv_id}/hide", headers=alice_headers)
    assert hide_resp.status_code == 200

    block_resp = await client.put(f"/api/v1/blocks/{bob_id}", headers=alice_headers)
    assert block_resp.status_code == 200, block_resp.text
    assert block_resp.headers.get("cache-control") == "no-store"
    payload = block_resp.json()
    assert payload["blocked_user"]["id"] == bob_id
    assert payload["blocked_user"]["display_name"] == "Bob"
    assert payload["blocked_user"]["username"] == "Bob_Two"
    assert payload["blocked_user"]["blocked_at"]

    # Repeat PUT is idempotent (no duplicate row)
    repeat_resp = await client.put(f"/api/v1/blocks/{bob_id}", headers=alice_headers)
    assert repeat_resp.status_code == 200, repeat_resp.text
    assert repeat_resp.json()["blocked_user"]["id"] == bob_id

    count = (
        await db_session.execute(
            text(
                "SELECT COUNT(*) FROM user_blocks "
                "WHERE blocker_user_id = :a AND blocked_user_id = :b"
            ),
            {"a": UUID(_user_id(alice)), "b": UUID(bob_id)},
        )
    ).scalar_one()
    assert count == 1

    # Pre-block history, unread count, and is_hidden are untouched
    conv_alice = await client.get(f"/api/v1/conversations/{conv_id}", headers=alice_headers)
    assert conv_alice.status_code == 200, conv_alice.text
    alice_data = conv_alice.json()
    assert alice_data["is_blocked_by_me"] is True
    assert "is_blocked_by_partner" not in alice_data
    assert alice_data["is_hidden"] is True
    assert alice_data["unread_count"] == 1
    assert alice_data["last_message_preview"] == "Hello before block"

    msgs_alice = await client.get(
        f"/api/v1/conversations/{conv_id}/messages", headers=alice_headers
    )
    assert msgs_alice.status_code == 200
    assert [m["body"] for m in msgs_alice.json()["items"]] == ["Hello before block"]

    # Bob never sees is_blocked_by_partner and sees is_blocked_by_me == False
    conv_bob = await client.get(f"/api/v1/conversations/{conv_id}", headers=bob_headers)
    assert conv_bob.status_code == 200
    bob_data = conv_bob.json()
    assert bob_data["is_blocked_by_me"] is False
    assert "is_blocked_by_partner" not in bob_data


@pytest.mark.asyncio
async def test_put_block_rejects_self_invalid_unauth_and_rate_limits(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    rate_limiter: InMemoryRateLimiter,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_sec",
        email="alice.sec@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob",
        username="bob_sec",
        email="bob.sec@example.com",
    )
    alice_headers = _auth_headers(alice)
    alice_id = _user_id(alice)
    bob_id = _user_id(bob)

    # Unauthenticated
    unauth = await client.put(f"/api/v1/blocks/{bob_id}")
    assert unauth.status_code == 401
    assert unauth.json()["error"]["code"] == "session_invalid"

    # Revoked session
    logout_resp = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": alice["refresh_token"]},
        headers=alice_headers,
    )
    assert logout_resp.status_code == 204
    revoked_resp = await client.put(f"/api/v1/blocks/{bob_id}", headers=alice_headers)
    assert revoked_resp.status_code == 401

    # Re-login Alice
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "alice_sec", "password": "ValidPass123!"},
    )
    assert login_resp.status_code == 200
    alice_headers = _auth_headers(login_resp.json())

    # Self-block rejected
    self_resp = await client.put(f"/api/v1/blocks/{alice_id}", headers=alice_headers)
    assert self_resp.status_code == 400
    assert self_resp.json()["error"]["code"] == "self_block_not_allowed"

    # Malformed UUID rejected neutrally
    bad_uuid = await client.put("/api/v1/blocks/not-a-uuid", headers=alice_headers)
    assert bad_uuid.status_code == 404
    assert bad_uuid.json()["error"]["code"] == "user_unavailable"

    # Non-existent UUID rejected neutrally
    missing = await client.put(f"/api/v1/blocks/{uuid4()}", headers=alice_headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "user_unavailable"

    # Rate limiting (20/60s)
    rate_limiter.reset_all()
    for _ in range(USER_BLOCK_USER_RULE.max_attempts):
        resp = await client.put(f"/api/v1/blocks/{bob_id}", headers=alice_headers)
        assert resp.status_code == 200
    throttled = await client.put(f"/api/v1/blocks/{bob_id}", headers=alice_headers)
    assert throttled.status_code == 429
    assert throttled.json()["error"]["code"] == "rate_limited"
    assert int(throttled.headers["retry-after"]) >= 1


@pytest.mark.asyncio
async def test_viewer_only_is_blocked_by_me_across_conversations_and_search(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_view",
        email="alice.view@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob",
        username="bob_view",
        email="bob.view@example.com",
    )
    alice_headers = _auth_headers(alice)
    bob_headers = _auth_headers(bob)
    bob_id = _user_id(bob)

    dm = await _open_dm(client, alice_headers, bob_id)
    conv_id = dm["id"]
    await _send_message(client, alice_headers, conv_id, "Hi Bob")

    block_resp = await client.put(f"/api/v1/blocks/{bob_id}", headers=alice_headers)
    assert block_resp.status_code == 200

    # GET /api/v1/conversations
    list_alice = await client.get("/api/v1/conversations", headers=alice_headers)
    assert list_alice.status_code == 200
    alice_item = next(i for i in list_alice.json()["items"] if i["id"] == conv_id)
    assert alice_item["is_blocked_by_me"] is True
    assert "is_blocked_by_partner" not in alice_item

    list_bob = await client.get("/api/v1/conversations", headers=bob_headers)
    assert list_bob.status_code == 200
    bob_item = next(i for i in list_bob.json()["items"] if i["id"] == conv_id)
    assert bob_item["is_blocked_by_me"] is False
    assert "is_blocked_by_partner" not in bob_item

    # POST /api/v1/conversations/dm
    reopen_alice = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": bob_id},
        headers=alice_headers,
    )
    assert reopen_alice.status_code == 200
    assert reopen_alice.json()["conversation"]["is_blocked_by_me"] is True
    assert "is_blocked_by_partner" not in reopen_alice.json()["conversation"]

    reopen_bob = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": _user_id(alice)},
        headers=bob_headers,
    )
    assert reopen_bob.status_code == 200
    assert reopen_bob.json()["conversation"]["is_blocked_by_me"] is False
    assert "is_blocked_by_partner" not in reopen_bob.json()["conversation"]

    # GET /api/v1/search
    search_alice = await client.get("/api/v1/search?q=bob_view", headers=alice_headers)
    assert search_alice.status_code == 200
    s_alice = search_alice.json()["conversations"][0]
    assert s_alice["is_blocked_by_me"] is True
    assert "is_blocked_by_partner" not in s_alice

    search_bob = await client.get("/api/v1/search?q=alice_view", headers=bob_headers)
    assert search_bob.status_code == 200
    s_bob = search_bob.json()["conversations"][0]
    assert s_bob["is_blocked_by_me"] is False
    assert "is_blocked_by_partner" not in s_bob


@pytest.mark.asyncio
async def test_blocking_query_port_methods(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    from app.modules.blocking.application.service import BlockingService

    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_port",
        email="alice.port@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob",
        username="bob_port",
        email="bob.port@example.com",
    )
    carol = await _register_user(
        client,
        fake_email_sender,
        display_name="Carol",
        username="carol_port",
        email="carol.port@example.com",
    )
    alice_id = UUID(_user_id(alice))
    bob_id = UUID(_user_id(bob))
    carol_id = UUID(_user_id(carol))

    resp = await client.put(f"/api/v1/blocks/{bob_id}", headers=_auth_headers(alice))
    assert resp.status_code == 200

    service = BlockingService(session=db_session)
    assert await service.is_blocked(blocker_id=alice_id, blocked_id=bob_id) is True
    assert await service.is_blocked(blocker_id=bob_id, blocked_id=alice_id) is False
    assert await service.is_blocked(blocker_id=alice_id, blocked_id=carol_id) is False

    assert await service.is_blocked_between(user_a_id=alice_id, user_b_id=bob_id) is True
    assert await service.is_blocked_between(user_a_id=bob_id, user_b_id=alice_id) is True
    assert await service.is_blocked_between(user_a_id=alice_id, user_b_id=carol_id) is False

    alice_state = await service.get_block_state_between(viewer_id=alice_id, partner_id=bob_id)
    assert alice_state.viewer_blocks_partner is True
    assert alice_state.partner_blocks_viewer is False
    assert alice_state.is_blocked_between is True

    bob_state = await service.get_block_state_between(viewer_id=bob_id, partner_id=alice_id)
    assert bob_state.viewer_blocks_partner is False
    assert bob_state.partner_blocks_viewer is True
    assert bob_state.is_blocked_between is True

    blocked_ids = await service.get_blocked_partner_ids(
        blocker_id=alice_id,
        candidate_ids={bob_id, carol_id},
    )
    assert blocked_ids == {bob_id}
    assert await service.get_blocked_partner_ids(blocker_id=alice_id, candidate_ids=set()) == set()


def test_ws_user_blocked_emitted_strictly_to_blocker(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _app, tc, _limiter = ws_env
    alice = _sync_register(
        tc, display_name="Alice", username="alice_ws", email="alice.ws@example.com"
    )
    bob = _sync_register(tc, display_name="Bob", username="bob_ws", email="bob.ws@example.com")
    alice_headers = _auth_headers(alice)
    bob_id = _user_id(bob)

    alice_ticket = _issue_ticket(tc, alice["access_token"])
    bob_ticket = _issue_ticket(tc, bob["access_token"])

    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_ticket}", headers={"Origin": ALLOWED_ORIGIN}
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_ticket}", headers={"Origin": ALLOWED_ORIGIN}
        ) as ws_bob,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"

        resp = tc.put(f"/api/v1/blocks/{bob_id}", headers=alice_headers)
        assert resp.status_code == 200, resp.text

        alice_evt = ws_alice.receive_json()
        assert alice_evt["v"] == 1
        assert alice_evt["type"] == "user_blocked"
        assert alice_evt["payload"]["blocked_user"]["id"] == bob_id
        assert alice_evt["payload"]["blocked_user"]["display_name"] == "Bob"
        assert alice_evt["payload"]["blocked_user"]["username"] == "bob_ws"

        # Repeat block emits 0 WS events; verify Bob received 0 events using ping/pong sentinel.
        repeat = tc.put(f"/api/v1/blocks/{bob_id}", headers=alice_headers)
        assert repeat.status_code == 200

        ws_alice.send_json({"v": 1, "type": "ping"})
        assert ws_alice.receive_json()["type"] == "pong"

        ws_bob.send_json({"v": 1, "type": "ping"})
        assert ws_bob.receive_json()["type"] == "pong"


@pytest.mark.asyncio
async def test_blocker_cannot_send_dm_and_mutual_block_rejects_both_sides(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_mut",
        email="alice.mut@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob",
        username="bob_mut",
        email="bob.mut@example.com",
    )
    alice_h = _auth_headers(alice)
    bob_h = _auth_headers(bob)
    alice_id = _user_id(alice)
    bob_id = _user_id(bob)

    dm = await _open_dm(client, alice_h, bob_id)
    conv_id = dm["id"]
    await _send_message(client, alice_h, conv_id, "Pre-block message")

    assert (await client.put(f"/api/v1/blocks/{bob_id}", headers=alice_h)).status_code == 200

    # Blocker send rejected 403
    alice_send = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "Should fail"},
        headers=alice_h,
    )
    assert alice_send.status_code == 403
    assert alice_send.json()["error"]["code"] == "conversation_blocked"
    assert alice_send.json()["error"]["message"] == "Unblock this user to send messages."

    # Mutual block: Bob also blocks Alice -> both rejected 403
    assert (await client.put(f"/api/v1/blocks/{alice_id}", headers=bob_h)).status_code == 200
    bob_send = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "Also fails under mutual block"},
        headers=bob_h,
    )
    assert bob_send.status_code == 403
    assert bob_send.json()["error"]["code"] == "conversation_blocked"


@pytest.mark.asyncio
async def test_blocked_user_send_is_isolated_and_interop_with_hide_clear(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_iso",
        email="alice.iso@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob",
        username="bob_iso",
        email="bob.iso@example.com",
    )
    alice_h = _auth_headers(alice)
    bob_h = _auth_headers(bob)
    alice_id = _user_id(alice)
    bob_id = _user_id(bob)

    dm = await _open_dm(client, alice_h, bob_id)
    conv_id = dm["id"]
    await _send_message(client, alice_h, conv_id, "Pre-block 1")
    await _send_message(client, bob_h, conv_id, "Pre-block 2")

    # Alice hides DM after recording pre-block state
    before_conv = (await client.get(f"/api/v1/conversations/{conv_id}", headers=alice_h)).json()
    before_last_msg_at = before_conv["last_message_at"]
    before_unread = before_conv["unread_count"]
    assert (
        await client.post(f"/api/v1/conversations/{conv_id}/hide", headers=alice_h)
    ).status_code == 200

    # Alice blocks Bob
    assert (await client.put(f"/api/v1/blocks/{bob_id}", headers=alice_h)).status_code == 200

    # Bob sends two isolated messages while blocked
    iso1 = await _send_message(client, bob_h, conv_id, "Isolated 1")
    iso2 = await _send_message(client, bob_h, conv_id, "Isolated 2")
    assert iso1["body"] == "Isolated 1"
    assert iso2["body"] == "Isolated 2"

    # DB verification: visible_only_to_user_id == Bob and conversations.last_message_at untouched
    row = (
        await db_session.execute(
            text("SELECT visible_only_to_user_id FROM messages WHERE id = :mid"),
            {"mid": UUID(iso1["id"])},
        )
    ).one()
    assert row.visible_only_to_user_id == UUID(bob_id)

    cm_bob = (
        await db_session.execute(
            text(
                "SELECT last_isolated_message_at FROM conversation_members "
                "WHERE conversation_id = :cid AND user_id = :uid"
            ),
            {"cid": UUID(conv_id), "uid": UUID(bob_id)},
        )
    ).one()
    assert cm_bob.last_isolated_message_at is not None

    # Bob sees both isolated messages in feed and sidebar preview
    bob_msgs = (
        await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=bob_h)
    ).json()["items"]
    assert [m["body"] for m in bob_msgs] == [
        "Pre-block 1",
        "Pre-block 2",
        "Isolated 1",
        "Isolated 2",
    ]
    bob_conv = (await client.get(f"/api/v1/conversations/{conv_id}", headers=bob_h)).json()
    assert bob_conv["last_message_preview"] == "Isolated 2"

    # Alice's hidden DM MUST NOT resurface, preview/timestamp/unread untouched
    alice_list = (await client.get("/api/v1/conversations", headers=alice_h)).json()["items"]
    assert all(item["id"] != conv_id for item in alice_list)

    alice_conv = (await client.get(f"/api/v1/conversations/{conv_id}", headers=alice_h)).json()
    assert alice_conv["is_hidden"] is True
    assert alice_conv["is_blocked_by_me"] is True
    assert alice_conv["last_message_at"] == before_last_msg_at
    assert alice_conv["last_message_preview"] == "Pre-block 2"
    assert alice_conv["unread_count"] == before_unread

    # Alice's message feed and older-history pagination never contain isolated messages
    alice_msgs_resp = await client.get(
        f"/api/v1/conversations/{conv_id}/messages?limit=1", headers=alice_h
    )
    assert alice_msgs_resp.status_code == 200
    assert [m["body"] for m in alice_msgs_resp.json()["items"]] == ["Pre-block 2"]
    cursor = alice_msgs_resp.json()["next_cursor"]
    assert cursor is not None
    older = await client.get(
        f"/api/v1/conversations/{conv_id}/messages?limit=10&before={cursor}",
        headers=alice_h,
    )
    assert [m["body"] for m in older.json()["items"]] == ["Pre-block 1"]

    # mark_conversation_read and clear_conversation for Alice ignore Bob's isolated seq
    read_resp = await client.post(
        f"/api/v1/conversations/{conv_id}/read",
        json={},
        headers=alice_h,
    )
    assert read_resp.status_code == 200
    assert read_resp.json()["last_read_seq"] < iso1["seq"]
    assert read_resp.json()["unread_count"] == 0

    clear_resp = await client.post(f"/api/v1/conversations/{conv_id}/clear", headers=alice_h)
    assert clear_resp.status_code == 200
    assert clear_resp.json()["cleared_before_seq"] < iso1["seq"]
    # Block remains active after clearing
    alice_after_clear = (
        await client.get(f"/api/v1/conversations/{conv_id}", headers=alice_h)
    ).json()
    assert alice_after_clear["is_blocked_by_me"] is True
    assert alice_after_clear["last_message_preview"] is None

    # Reopening hidden blocked DM restores it with is_blocked_by_me == True
    reopen = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": bob_id},
        headers=alice_h,
    )
    assert reopen.status_code == 200
    assert reopen.json()["conversation"]["is_hidden"] is False
    assert reopen.json()["conversation"]["is_blocked_by_me"] is True

    # Bob's pre-block and isolated history remain intact
    bob_msgs_after = (
        await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=bob_h)
    ).json()["items"]
    assert len(bob_msgs_after) == 4

    # Search for Bob does not duplicate DM in Users when Bob has isolated messages
    bob_search = (await client.get("/api/v1/search?q=alice_iso", headers=bob_h)).json()
    assert len(bob_search["conversations"]) == 1
    assert all(u["id"] != alice_id for u in bob_search["users"])


def test_ws_blocked_user_send_emits_only_to_sender(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _app, tc, _limiter = ws_env
    alice = _sync_register(
        tc, display_name="Alice", username="alice_ws_iso", email="alice.ws.iso@example.com"
    )
    bob = _sync_register(
        tc, display_name="Bob", username="bob_ws_iso", email="bob.ws.iso@example.com"
    )
    alice_h = _auth_headers(alice)
    bob_h = _auth_headers(bob)
    bob_id = _user_id(bob)

    dm_resp = tc.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": bob_id},
        headers=alice_h,
    )
    assert dm_resp.status_code == 201
    conv_id = str(dm_resp.json()["conversation"]["id"])

    alice_ticket = _issue_ticket(tc, alice["access_token"])
    bob_ticket = _issue_ticket(tc, bob["access_token"])

    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_ticket}", headers={"Origin": ALLOWED_ORIGIN}
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_ticket}", headers={"Origin": ALLOWED_ORIGIN}
        ) as ws_bob,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"

        assert tc.put(f"/api/v1/blocks/{bob_id}", headers=alice_h).status_code == 200
        assert _receive_event(ws_alice)["type"] == "user_blocked"

        send_resp = tc.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"body": "Secretly isolated"},
            headers=bob_h,
        )
        assert send_resp.status_code == 201, send_resp.text

        bob_evt = _receive_event(ws_bob)
        assert bob_evt["type"] == "message_created"
        assert bob_evt["payload"]["message"]["body"] == "Secretly isolated"
        assert bob_evt["payload"]["conversation"]["last_message_preview"] == "Secretly isolated"

        # Alice receives 0 events for Bob's isolated send (verified via ping/pong sentinel).
        ws_alice.send_json({"v": 1, "type": "ping"})
        assert _receive_event(ws_alice)["type"] == "pong"


@pytest.mark.asyncio
async def test_unblock_user_removes_block_idempotent_and_auth_guards(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
    rate_limiter: InMemoryRateLimiter,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_unblk",
        email="alice.unblk@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob",
        username="bob_unblk",
        email="bob.unblk@example.com",
    )
    alice_h = _auth_headers(alice)
    alice_id = _user_id(alice)
    bob_id = _user_id(bob)

    # Unauthenticated rejected 401
    unauth = await client.delete(f"/api/v1/blocks/{bob_id}")
    assert unauth.status_code == 401

    # Malformed UUID rejected 404 user_unavailable
    bad = await client.delete("/api/v1/blocks/not-a-uuid", headers=alice_h)
    assert bad.status_code == 404
    assert bad.json()["error"]["code"] == "user_unavailable"

    # Block then unblock removes row
    assert (await client.put(f"/api/v1/blocks/{bob_id}", headers=alice_h)).status_code == 200
    resp = await client.delete(f"/api/v1/blocks/{bob_id}", headers=alice_h)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"unblocked_user_id": bob_id}

    count = (
        await db_session.execute(
            text(
                "SELECT COUNT(*) FROM user_blocks "
                "WHERE blocker_user_id = :blocker AND blocked_user_id = :blocked"
            ),
            {"blocker": UUID(alice_id), "blocked": UUID(bob_id)},
        )
    ).scalar_one()
    assert count == 0

    # Idempotent repeat unblock returns 200 OK
    repeat = await client.delete(f"/api/v1/blocks/{bob_id}", headers=alice_h)
    assert repeat.status_code == 200, repeat.text
    assert repeat.json() == {"unblocked_user_id": bob_id}

    # Rate limit enforcement (USER_UNBLOCK_USER_RULE = 20/60s)
    rate_limiter.reset_all()
    for _ in range(USER_UNBLOCK_USER_RULE.max_attempts):
        r = await client.delete(f"/api/v1/blocks/{bob_id}", headers=alice_h)
        assert r.status_code == 200
    throttled = await client.delete(f"/api/v1/blocks/{bob_id}", headers=alice_h)
    assert throttled.status_code == 429
    assert throttled.json()["error"]["code"] == "rate_limited"
    assert "retry-after" in {k.lower() for k in throttled.headers}


@pytest.mark.asyncio
async def test_unblock_restores_messaging_with_zero_retroactive_delivery(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    from app.modules.blocking.infrastructure.repository import BlockingRepository

    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_retro",
        email="alice.retro@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob",
        username="bob_retro",
        email="bob.retro@example.com",
    )
    alice_h = _auth_headers(alice)
    bob_h = _auth_headers(bob)
    alice_id = _user_id(alice)
    bob_id = _user_id(bob)

    dm = await _open_dm(client, alice_h, bob_id)
    conv_id = dm["id"]
    await _send_message(client, alice_h, conv_id, "Pre-block hello")
    await _send_message(client, bob_h, conv_id, "Pre-block reply")

    # Alice blocks Bob; Bob sends two isolated messages
    assert (await client.put(f"/api/v1/blocks/{bob_id}", headers=alice_h)).status_code == 200
    await _send_message(client, bob_h, conv_id, "Attempt 1 while blocked")
    await _send_message(client, bob_h, conv_id, "Attempt 2 while blocked")

    # Alice unblocks Bob
    unblk = await client.delete(f"/api/v1/blocks/{bob_id}", headers=alice_h)
    assert unblk.status_code == 200, unblk.text

    # Port reports no active block between Alice and Bob
    repo = BlockingRepository(db_session)
    assert not await repo.is_blocked_between(user_a_id=UUID(alice_id), user_b_id=UUID(bob_id))

    # Alice's conversation detail reflects is_blocked_by_me == False and pre-block preview
    alice_conv = (await client.get(f"/api/v1/conversations/{conv_id}", headers=alice_h)).json()
    assert alice_conv["is_blocked_by_me"] is False
    assert alice_conv["last_message_preview"] == "Pre-block reply"

    # Alice never receives blocked-period attempts; pre-block history preserved
    alice_msgs = (
        await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=alice_h)
    ).json()["items"]
    assert [m["body"] for m in alice_msgs] == ["Pre-block hello", "Pre-block reply"]

    # Bob permanently retains pre-block history AND both blocked-period attempts
    bob_msgs = (
        await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=bob_h)
    ).json()["items"]
    assert [m["body"] for m in bob_msgs] == [
        "Pre-block hello",
        "Pre-block reply",
        "Attempt 1 while blocked",
        "Attempt 2 while blocked",
    ]

    # Bidirectional messaging works normally going forward
    await _send_message(client, alice_h, conv_id, "Welcome back")
    await _send_message(client, bob_h, conv_id, "Good to be back")

    alice_after = (
        await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=alice_h)
    ).json()["items"]
    assert [m["body"] for m in alice_after] == [
        "Pre-block hello",
        "Pre-block reply",
        "Welcome back",
        "Good to be back",
    ]

    bob_after = (
        await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=bob_h)
    ).json()["items"]
    assert [m["body"] for m in bob_after] == [
        "Pre-block hello",
        "Pre-block reply",
        "Attempt 1 while blocked",
        "Attempt 2 while blocked",
        "Welcome back",
        "Good to be back",
    ]


@pytest.mark.asyncio
async def test_asymmetric_unblock_under_mutual_block_preserves_zero_leakage(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_asym",
        email="alice.asym@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob",
        username="bob_asym",
        email="bob.asym@example.com",
    )
    alice_h = _auth_headers(alice)
    bob_h = _auth_headers(bob)
    alice_id = _user_id(alice)
    bob_id = _user_id(bob)

    dm = await _open_dm(client, alice_h, bob_id)
    conv_id = dm["id"]
    await _send_message(client, alice_h, conv_id, "Shared pre-block")

    # Mutual block
    assert (await client.put(f"/api/v1/blocks/{bob_id}", headers=alice_h)).status_code == 200
    assert (await client.put(f"/api/v1/blocks/{alice_id}", headers=bob_h)).status_code == 200

    # Alice unblocks Bob while Bob's block remains active
    assert (await client.delete(f"/api/v1/blocks/{bob_id}", headers=alice_h)).status_code == 200

    alice_conv = (await client.get(f"/api/v1/conversations/{conv_id}", headers=alice_h)).json()
    assert alice_conv["is_blocked_by_me"] is False
    assert "is_blocked_by_partner" not in alice_conv

    # Alice sends a DM -> normal 201 Created, discreetly isolated strictly to Alice
    alice_iso = await _send_message(client, alice_h, conv_id, "Alice after asym unblock")
    row = (
        await db_session.execute(
            text("SELECT visible_only_to_user_id FROM messages WHERE id = :mid"),
            {"mid": UUID(alice_iso["id"])},
        )
    ).one()
    assert row.visible_only_to_user_id == UUID(alice_id)

    # Bob still cannot send (still blocking Alice)
    bob_send = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "Blocked by self"},
        headers=bob_h,
    )
    assert bob_send.status_code == 403
    assert bob_send.json()["error"]["code"] == "conversation_blocked"

    # Bob never sees Alice's isolated message (even after Bob later unblocks Alice)
    assert (await client.delete(f"/api/v1/blocks/{alice_id}", headers=bob_h)).status_code == 200
    bob_msgs = (
        await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=bob_h)
    ).json()["items"]
    assert [m["body"] for m in bob_msgs] == ["Shared pre-block"]

    alice_msgs = (
        await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=alice_h)
    ).json()["items"]
    assert [m["body"] for m in alice_msgs] == ["Shared pre-block", "Alice after asym unblock"]


def test_ws_unblock_emits_only_to_acting_user_and_silent_on_repeat(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _app, tc, _limiter = ws_env
    alice = _sync_register(
        tc, display_name="Alice", username="alice_ws_unblk", email="alice.ws.unblk@example.com"
    )
    bob = _sync_register(
        tc, display_name="Bob", username="bob_ws_unblk", email="bob.ws.unblk@example.com"
    )
    alice_h = _auth_headers(alice)
    bob_id = _user_id(bob)

    alice_ticket = _issue_ticket(tc, alice["access_token"])
    bob_ticket = _issue_ticket(tc, bob["access_token"])

    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_ticket}", headers={"Origin": ALLOWED_ORIGIN}
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_ticket}", headers={"Origin": ALLOWED_ORIGIN}
        ) as ws_bob,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"

        assert tc.put(f"/api/v1/blocks/{bob_id}", headers=alice_h).status_code == 200
        assert ws_alice.receive_json()["type"] == "user_blocked"

        unblk = tc.delete(f"/api/v1/blocks/{bob_id}", headers=alice_h)
        assert unblk.status_code == 200, unblk.text

        alice_evt = ws_alice.receive_json()
        assert alice_evt["v"] == 1
        assert alice_evt["type"] == "user_unblocked"
        assert alice_evt["payload"]["unblocked_user_id"] == bob_id

        # Repeat unblock emits 0 WS events; verify Bob received 0 events using ping/pong sentinel.
        repeat = tc.delete(f"/api/v1/blocks/{bob_id}", headers=alice_h)
        assert repeat.status_code == 200

        ws_alice.send_json({"v": 1, "type": "ping"})
        assert ws_alice.receive_json()["type"] == "pong"

        ws_bob.send_json({"v": 1, "type": "ping"})
        assert ws_bob.receive_json()["type"] == "pong"


@pytest.mark.asyncio
async def test_list_blocked_users_empty_ordering_live_display_name_and_ownership(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_blklist",
        email="alice.blklist@example.com",
    )
    sam = await _register_user(
        client,
        fake_email_sender,
        display_name="Sam",
        username="Sam_Dev",
        email="sam.blklist@example.com",
    )
    charlie = await _register_user(
        client,
        fake_email_sender,
        display_name="Charlie",
        username="Charlie_QA",
        email="charlie.blklist@example.com",
    )
    alice_h = _auth_headers(alice)
    sam_h = _auth_headers(sam)
    charlie_h = _auth_headers(charlie)
    alice_id = _user_id(alice)
    sam_id = _user_id(sam)
    charlie_id = _user_id(charlie)

    # Empty state when 0 users blocked
    empty_resp = await client.get("/api/v1/blocks", headers=alice_h)
    assert empty_resp.status_code == 200, empty_resp.text
    assert empty_resp.json() == {"items": []}

    # Cache-Control: no-store enforced on /api/v1/blocks
    assert "no-store" in empty_resp.headers.get("cache-control", "").lower()

    # Block Sam first, then Charlie -> Charlie should appear first (blocked_at DESC)
    assert (await client.put(f"/api/v1/blocks/{sam_id}", headers=alice_h)).status_code == 200
    assert (await client.put(f"/api/v1/blocks/{charlie_id}", headers=alice_h)).status_code == 200

    list_resp = await client.get("/api/v1/blocks", headers=alice_h)
    assert list_resp.status_code == 200, list_resp.text
    items = list_resp.json()["items"]
    assert [item["id"] for item in items] == [charlie_id, sam_id]
    assert items[1]["display_name"] == "Sam"
    assert items[1]["username"] == "Sam_Dev"
    assert items[0]["display_name"] == "Charlie"
    assert items[0]["username"] == "Charlie_QA"

    # Strict tie-breaker ordering: same blocked_at sorts by id ASC
    await db_session.execute(
        text(
            "UPDATE user_blocks SET created_at = '2026-12-27T12:00:00Z' "
            "WHERE blocker_user_id = :blocker"
        ),
        {"blocker": UUID(alice_id)},
    )
    await db_session.commit()
    tied_resp = await client.get("/api/v1/blocks", headers=alice_h)
    assert tied_resp.status_code == 200
    expected_asc = sorted([sam_id, charlie_id])
    assert [item["id"] for item in tied_resp.json()["items"]] == expected_asc

    # Live display-name update (US-04) with consecutive internal spaces reflects immediately
    # while original-casing @username stays unchanged.
    rename_resp = await client.patch(
        "/api/v1/users/me",
        json={"display_name": "Samantha  Lee"},
        headers=sam_h,
    )
    assert rename_resp.status_code == 200, rename_resp.text

    refreshed = await client.get("/api/v1/blocks", headers=alice_h)
    assert refreshed.status_code == 200
    sam_entry = next(item for item in refreshed.json()["items"] if item["id"] == sam_id)
    assert sam_entry["display_name"] == "Samantha  Lee"
    assert sam_entry["username"] == "Sam_Dev"

    # Strict per-user ownership: Sam and Charlie see empty lists
    assert (await client.get("/api/v1/blocks", headers=sam_h)).json() == {"items": []}
    assert (await client.get("/api/v1/blocks", headers=charlie_h)).json() == {"items": []}

    # Unblocking removes the entry immediately
    assert (await client.delete(f"/api/v1/blocks/{sam_id}", headers=alice_h)).status_code == 200
    after_unblock = (await client.get("/api/v1/blocks", headers=alice_h)).json()["items"]
    assert [item["id"] for item in after_unblock] == [charlie_id]


@pytest.mark.asyncio
async def test_list_blocked_users_rejects_unauthenticated_and_revoked_session(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    # Unauthenticated request -> 401
    unauth = await client.get("/api/v1/blocks")
    assert unauth.status_code == 401

    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice",
        username="alice_blkauth",
        email="alice.blkauth@example.com",
    )
    alice_h = _auth_headers(alice)

    # Logout revokes session -> subsequent GET /api/v1/blocks returns 401
    logout_resp = await client.post("/api/v1/auth/logout", headers=alice_h)
    assert logout_resp.status_code in (200, 204), logout_resp.text

    revoked_resp = await client.get("/api/v1/blocks", headers=alice_h)
    assert revoked_resp.status_code == 401
