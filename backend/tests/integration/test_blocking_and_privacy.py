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
from app.core.rate_limit import USER_BLOCK_USER_RULE, InMemoryRateLimiter
from app.main import create_app
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender
from app.modules.realtime.infrastructure.ticket_store import InMemoryWsTicketStore

ALLOWED_ORIGIN = "http://localhost:5173"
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

    msgs_alice = await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=alice_headers)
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
    assert (
        await service.get_blocked_partner_ids(blocker_id=alice_id, candidate_ids=set()) == set()
    )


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
