from __future__ import annotations

from collections.abc import Generator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings
from app.core.rate_limit import InMemoryRateLimiter
from app.main import create_app
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender
from app.modules.realtime.infrastructure.ticket_store import InMemoryWsTicketStore

ALLOWED_ORIGIN = "http://localhost:5173"
TRUNCATE_SQL = (
    "TRUNCATE TABLE message_receipts, user_blocks, messages, conversation_members, "
    "conversations, password_reset_tokens, device_sessions, users "
    "RESTART IDENTITY CASCADE"
)


async def _truncate_db(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.execute(text(TRUNCATE_SQL))


def _call_portal(tc: TestClient, func: Any, *args: Any) -> Any:
    assert tc.portal is not None
    return tc.portal.call(func, *args)


@pytest.fixture
def env(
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


def _register_user(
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


def _auth_headers(auth_payload: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {auth_payload['access_token']}"}


def _user_id(auth_payload: dict[str, Any]) -> str:
    return str(auth_payload["user"]["id"])


def _issue_ticket(tc: TestClient, auth_payload: dict[str, Any]) -> str:
    resp = tc.post("/api/v1/auth/ws-ticket", headers=_auth_headers(auth_payload))
    assert resp.status_code == 200, resp.text
    return str(resp.json()["ticket"])


def _open_dm(
    tc: TestClient,
    auth_payload: dict[str, Any],
    recipient_id: str,
) -> dict[str, Any]:
    resp = tc.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": recipient_id},
        headers=_auth_headers(auth_payload),
    )
    assert resp.status_code in (200, 201), resp.text
    return resp.json()["conversation"]  # type: ignore[no-any-return]


def _send_message(
    tc: TestClient,
    auth_payload: dict[str, Any],
    conversation_id: str,
    body: str,
) -> dict[str, Any]:
    resp = tc.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"body": body},
        headers=_auth_headers(auth_payload),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()  # type: ignore[no-any-return]


def _list_messages(
    tc: TestClient,
    auth_payload: dict[str, Any],
    conversation_id: str,
    limit: int = 50,
) -> list[dict[str, Any]]:
    resp = tc.get(
        f"/api/v1/conversations/{conversation_id}/messages",
        params={"limit": limit},
        headers=_auth_headers(auth_payload),
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["items"]  # type: ignore[no-any-return]


def _mark_read(
    tc: TestClient,
    auth_payload: dict[str, Any],
    conversation_id: str,
    last_read_seq: int | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    if last_read_seq is not None:
        payload["last_read_seq"] = last_read_seq
    resp = tc.post(
        f"/api/v1/conversations/{conversation_id}/read",
        json=payload,
        headers=_auth_headers(auth_payload),
    )
    assert resp.status_code == 200, resp.text
    return resp.json()  # type: ignore[no-any-return]


def _block_user(
    tc: TestClient,
    auth_payload: dict[str, Any],
    target_user_id: str,
) -> None:
    resp = tc.put(
        f"/api/v1/blocks/{target_user_id}",
        headers=_auth_headers(auth_payload),
    )
    assert resp.status_code in (200, 204), resp.text


def _unblock_user(
    tc: TestClient,
    auth_payload: dict[str, Any],
    target_user_id: str,
) -> None:
    resp = tc.delete(
        f"/api/v1/blocks/{target_user_id}",
        headers=_auth_headers(auth_payload),
    )
    assert resp.status_code in (200, 204), resp.text


def _receive_until_type(ws: Any, expected_type: str, max_events: int = 10) -> dict[str, Any]:
    seen: list[str] = []
    for _ in range(max_events):
        event = ws.receive_json()
        event_type = event.get("type")
        seen.append(str(event_type))
        if event_type == expected_type:
            return event  # type: ignore[no-any-return]
    raise AssertionError(f"Expected WS event {expected_type!r}, saw {seen}")


# ---------------------------------------------------------------------------
# US1 (US-37): Direct Message Delivery & Read Receipts
# ---------------------------------------------------------------------------


def test_dm_offline_hold_then_live_delivered_on_reconnect_then_read(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="alice_rcpt", email="a_rcpt@ex.com")
    bob = _register_user(tc, display_name="Bob", username="bob_rcpt", email="b_rcpt@ex.com")
    dm = _open_dm(tc, alice, _user_id(bob))
    conv_id = str(dm["id"])

    alice_ticket = _issue_ticket(tc, alice)
    with tc.websocket_connect(
        f"/api/v1/ws?ticket={alice_ticket}", headers={"origin": ALLOWED_ORIGIN}
    ) as ws_alice:
        connected = ws_alice.receive_json()
        assert connected["type"] == "connected"

        # Bob is offline: message MUST stay at "sent".
        sent_msg = _send_message(tc, alice, conv_id, "Hey Bob, are you around?")
        assert sent_msg["receipt_status"] == "sent"

        created_evt = _receive_until_type(ws_alice, "message_created")
        assert created_evt["payload"]["message"]["receipt_status"] == "sent"

        persisted_offline = _list_messages(tc, alice, conv_id)
        assert persisted_offline[-1]["receipt_status"] == "sent"

        # Bob connects (without opening the DM): message transitions live to "delivered".
        bob_ticket = _issue_ticket(tc, bob)
        with tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_ticket}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_bob:
            assert ws_bob.receive_json()["type"] == "connected"

            delivered_evt = _receive_until_type(ws_alice, "message_receipt_updated")
            assert delivered_evt["v"] == 1
            assert delivered_evt["payload"]["conversation_id"] == conv_id
            assert delivered_evt["payload"]["updates"] == [
                {
                    "message_id": sent_msg["id"],
                    "seq": sent_msg["seq"],
                    "receipt_status": "delivered",
                }
            ]

            persisted_delivered = _list_messages(tc, alice, conv_id)
            assert persisted_delivered[-1]["receipt_status"] == "delivered"

            # Bob opens/reads the DM: message transitions live to "read".
            _mark_read(tc, bob, conv_id, last_read_seq=int(sent_msg["seq"]))
            read_evt = _receive_until_type(ws_alice, "message_receipt_updated")
            assert read_evt["payload"]["conversation_id"] == conv_id
            assert read_evt["payload"]["updates"] == [
                {
                    "message_id": sent_msg["id"],
                    "seq": sent_msg["seq"],
                    "receipt_status": "read",
                }
            ]

            persisted_read = _list_messages(tc, alice, conv_id)
            assert persisted_read[-1]["receipt_status"] == "read"

        # Strict monotonicity: Bob reconnecting and re-reading never regresses "read".
        bob_ticket_2 = _issue_ticket(tc, bob)
        with tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_ticket_2}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_bob_2:
            assert ws_bob_2.receive_json()["type"] == "connected"
            _mark_read(tc, bob, conv_id, last_read_seq=int(sent_msg["seq"]))
            after_reconnect = _list_messages(tc, alice, conv_id)
            assert after_reconnect[-1]["receipt_status"] == "read"


def test_dm_send_to_online_recipient_delivers_live(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="alice_on", email="a_on@ex.com")
    bob = _register_user(tc, display_name="Bob", username="bob_on", email="b_on@ex.com")
    dm = _open_dm(tc, alice, _user_id(bob))
    conv_id = str(dm["id"])

    alice_ticket = _issue_ticket(tc, alice)
    bob_ticket = _issue_ticket(tc, bob)
    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_ticket}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_ticket}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_bob,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"

        sent_msg = _send_message(tc, alice, conv_id, "Live delivery test")
        assert sent_msg["receipt_status"] == "sent"

        bob_created = _receive_until_type(ws_bob, "message_created")
        assert bob_created["payload"]["message"]["id"] == sent_msg["id"]

        delivered_evt = _receive_until_type(ws_alice, "message_receipt_updated")
        assert delivered_evt["payload"]["updates"] == [
            {
                "message_id": sent_msg["id"],
                "seq": sent_msg["seq"],
                "receipt_status": "delivered",
            }
        ]

        persisted = _list_messages(tc, alice, conv_id)
        assert persisted[-1]["receipt_status"] == "delivered"


def test_dm_large_unread_cursor_defers_read_beyond_last_read_seq(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, limiter = env
    alice = _register_user(tc, display_name="Alice", username="alice_55", email="a_55@ex.com")
    bob = _register_user(tc, display_name="Bob", username="bob_55", email="b_55@ex.com")
    dm = _open_dm(tc, alice, _user_id(bob))
    conv_id = str(dm["id"])

    sent_ids_and_seqs: list[tuple[str, int]] = []
    for idx in range(55):
        if idx > 0 and idx % 15 == 0:
            limiter.reset_all()
        msg = _send_message(tc, alice, conv_id, f"Unread message {idx + 1}")
        sent_ids_and_seqs.append((str(msg["id"]), int(msg["seq"])))

    bob_ticket = _issue_ticket(tc, bob)
    with tc.websocket_connect(
        f"/api/v1/ws?ticket={bob_ticket}", headers={"origin": ALLOWED_ORIGIN}
    ) as ws_bob:
        assert ws_bob.receive_json()["type"] == "connected"

        # All 55 messages should now be delivered.
        all_msgs = _list_messages(tc, alice, conv_id, limit=100)
        assert len(all_msgs) == 55
        assert all(m["receipt_status"] == "delivered" for m in all_msgs)

        # Advance Bob's cursor only through message 25.
        cutoff_seq = sent_ids_and_seqs[24][1]
        _mark_read(tc, bob, conv_id, last_read_seq=cutoff_seq)

        after_partial = _list_messages(tc, alice, conv_id, limit=100)
        for msg in after_partial:
            expected = "read" if int(msg["seq"]) <= cutoff_seq else "delivered"
            assert msg["receipt_status"] == expected


def test_dm_blocked_period_send_stays_sent_permanently(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="alice_blk", email="a_blk@ex.com")
    bob = _register_user(tc, display_name="Bob", username="bob_blk", email="b_blk@ex.com")
    dm = _open_dm(tc, alice, _user_id(bob))
    conv_id = str(dm["id"])

    _block_user(tc, alice, _user_id(bob))

    alice_ticket = _issue_ticket(tc, alice)
    with tc.websocket_connect(
        f"/api/v1/ws?ticket={alice_ticket}", headers={"origin": ALLOWED_ORIGIN}
    ) as ws_alice:
        assert ws_alice.receive_json()["type"] == "connected"

        isolated_msg = _send_message(tc, bob, conv_id, "Sent while blocked")
        assert isolated_msg["receipt_status"] == "sent"

        # Even if Alice calls read while blocked, Bob's isolated message stays "sent".
        _mark_read(tc, alice, conv_id)
        bob_msgs_during = _list_messages(tc, bob, conv_id)
        assert bob_msgs_during[-1]["receipt_status"] == "sent"

        # After Alice unblocks Bob and reads again, the blocked-period message STILL stays "sent".
        _unblock_user(tc, alice, _user_id(bob))
        _mark_read(tc, alice, conv_id)
        bob_msgs_after = _list_messages(tc, bob, conv_id)
        assert bob_msgs_after[-1]["receipt_status"] == "sent"


def test_deleted_message_exposes_null_receipt_status(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="alice_del", email="a_del@ex.com")
    bob = _register_user(tc, display_name="Bob", username="bob_del", email="b_del@ex.com")
    dm = _open_dm(tc, alice, _user_id(bob))
    conv_id = str(dm["id"])

    sent_msg = _send_message(tc, alice, conv_id, "Delete me")
    assert sent_msg["receipt_status"] == "sent"

    del_resp = tc.delete(
        f"/api/v1/conversations/{conv_id}/messages/{sent_msg['id']}",
        headers=_auth_headers(alice),
    )
    assert del_resp.status_code == 200, del_resp.text

    items = _list_messages(tc, alice, conv_id)
    assert len(items) == 1
    assert items[0]["is_deleted"] is True
    assert items[0]["receipt_status"] is None
