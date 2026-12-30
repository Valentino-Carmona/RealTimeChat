from __future__ import annotations

from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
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


def _receive_until_type(
    ws: Any,
    expected_type: str,
    max_events: int = 10,
    timeout_seconds: float = 3.0,
) -> dict[str, Any]:
    seen: list[str] = []
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        for _ in range(max_events):
            future = executor.submit(ws.receive_json)
            try:
                event = future.result(timeout=timeout_seconds)
            except FuturesTimeoutError as exc:
                raise AssertionError(
                    f"Timed out after {timeout_seconds}s waiting for WS event "
                    f"{expected_type!r}, saw {seen}"
                ) from exc
            event_type = event.get("type")
            seen.append(str(event_type))
            if event_type == expected_type:
                return event  # type: ignore[no-any-return]
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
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


# ---------------------------------------------------------------------------
# US2 (US-38): Group Receipts & Message Details
# ---------------------------------------------------------------------------


def _create_group(
    tc: TestClient,
    auth_payload: dict[str, Any],
    *,
    name: str,
    member_ids: list[str],
    description: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"name": name, "member_ids": member_ids}
    if description is not None:
        payload["description"] = description
    resp = tc.post(
        "/api/v1/conversations/groups",
        json=payload,
        headers=_auth_headers(auth_payload),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["group"]  # type: ignore[no-any-return]


def _add_group_members(
    tc: TestClient,
    auth_payload: dict[str, Any],
    conversation_id: str,
    user_ids: list[str],
) -> None:
    resp = tc.post(
        f"/api/v1/conversations/{conversation_id}/members",
        json={"user_ids": user_ids},
        headers=_auth_headers(auth_payload),
    )
    assert resp.status_code == 200, resp.text


def _remove_group_member(
    tc: TestClient,
    auth_payload: dict[str, Any],
    conversation_id: str,
    member_user_id: str,
) -> None:
    resp = tc.delete(
        f"/api/v1/conversations/{conversation_id}/members/{member_user_id}",
        headers=_auth_headers(auth_payload),
    )
    assert resp.status_code == 200, resp.text


def _leave_group(
    tc: TestClient,
    auth_payload: dict[str, Any],
    conversation_id: str,
) -> None:
    resp = tc.post(
        f"/api/v1/conversations/{conversation_id}/leave",
        headers=_auth_headers(auth_payload),
    )
    assert resp.status_code == 200, resp.text


def _get_message_details(
    tc: TestClient,
    auth_payload: dict[str, Any],
    conversation_id: str,
    message_id: str,
) -> Any:
    return tc.get(
        f"/api/v1/conversations/{conversation_id}/messages/{message_id}/details",
        headers=_auth_headers(auth_payload),
    )


def _update_display_name(
    tc: TestClient,
    auth_payload: dict[str, Any],
    display_name: str,
) -> None:
    resp = tc.patch(
        "/api/v1/users/me",
        json={"display_name": display_name},
        headers=_auth_headers(auth_payload),
    )
    assert resp.status_code == 200, resp.text


def test_group_receipt_progression_partial_read_and_details_partition(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="grp_alice", email="ga@ex.com")
    bob = _register_user(tc, display_name="Bob", username="grp_bob", email="gb@ex.com")
    carol = _register_user(tc, display_name="Carol", username="grp_carol", email="gc@ex.com")
    group = _create_group(
        tc,
        alice,
        name="Receipt Group",
        member_ids=[_user_id(bob), _user_id(carol)],
    )
    conv_id = str(group["id"])

    alice_t = _issue_ticket(tc, alice)
    bob_t = _issue_ticket(tc, bob)
    carol_t = _issue_ticket(tc, carol)
    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_bob,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={carol_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_carol,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"
        assert ws_carol.receive_json()["type"] == "connected"

        msg = _send_message(tc, alice, conv_id, "Hello team!")
        assert msg["receipt_status"] == "sent"

        delivered_evt = _receive_until_type(ws_alice, "message_receipt_updated")
        assert delivered_evt["payload"]["conversation_id"] == conv_id
        assert delivered_evt["payload"]["updates"] == [
            {
                "message_id": msg["id"],
                "seq": msg["seq"],
                "receipt_status": "delivered",
            }
        ]

        # Only Bob reads -> aggregate MUST stay "delivered".
        _mark_read(tc, bob, conv_id, last_read_seq=int(msg["seq"]))
        partial_evt = _receive_until_type(ws_alice, "message_receipt_updated")
        assert partial_evt["payload"]["updates"][0]["message_id"] == msg["id"]
        assert partial_evt["payload"]["updates"][0]["receipt_status"] == "delivered"

        details_resp = _get_message_details(tc, alice, conv_id, str(msg["id"]))
        assert details_resp.status_code == 200, details_resp.text
        details = details_resp.json()
        assert details["message_id"] == msg["id"]
        assert details["conversation_id"] == conv_id
        assert details["receipt_status"] == "delivered"
        assert [r["user_id"] for r in details["read_by"]] == [_user_id(bob)]
        assert details["read_by"][0]["display_name"] == "Bob"
        assert details["read_by"][0]["username"] == "grp_bob"
        assert details["read_by"][0]["read_at"] is not None
        assert [u["user_id"] for u in details["unread_by"]] == [_user_id(carol)]
        assert details["unread_by"][0]["display_name"] == "Carol"
        assert details["unread_by"][0]["username"] == "grp_carol"

        # Disjoint partition check
        read_ids = {r["user_id"] for r in details["read_by"]}
        unread_ids = {u["user_id"] for u in details["unread_by"]}
        assert read_ids.isdisjoint(unread_ids)
        assert read_ids | unread_ids == {_user_id(bob), _user_id(carol)}

        # Carol reads -> aggregate transitions live to "read" and read_by sorts read_at DESC.
        _mark_read(tc, carol, conv_id, last_read_seq=int(msg["seq"]))
        read_evt = _receive_until_type(ws_alice, "message_receipt_updated")
        assert read_evt["payload"]["updates"] == [
            {
                "message_id": msg["id"],
                "seq": msg["seq"],
                "receipt_status": "read",
            }
        ]

        # Live display_name update reflects in Message details.
        _update_display_name(tc, carol, "Carolina")

        details_after_resp = _get_message_details(tc, alice, conv_id, str(msg["id"]))
        assert details_after_resp.status_code == 200, details_after_resp.text
        details_after = details_after_resp.json()
        assert details_after["receipt_status"] == "read"
        assert [r["user_id"] for r in details_after["read_by"]] == [
            _user_id(carol),
            _user_id(bob),
        ]
        assert details_after["read_by"][0]["display_name"] == "Carolina"
        assert details_after["unread_by"] == []


def test_group_receipt_recalculates_on_unread_leave_and_removal(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="dep_alice", email="da@ex.com")
    bob = _register_user(tc, display_name="Bob", username="dep_bob", email="db@ex.com")
    carol = _register_user(tc, display_name="Carol", username="dep_carol", email="dc@ex.com")
    group = _create_group(
        tc,
        alice,
        name="Departure Group",
        member_ids=[_user_id(bob), _user_id(carol)],
    )
    conv_id = str(group["id"])

    alice_t = _issue_ticket(tc, alice)
    bob_t = _issue_ticket(tc, bob)
    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_bob,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"

        # Carol is offline -> msg1 stays "sent" while Bob receives and reads it.
        msg1 = _send_message(tc, alice, conv_id, "Waiting on Carol")
        assert msg1["receipt_status"] == "sent"
        _mark_read(tc, bob, conv_id, last_read_seq=int(msg1["seq"]))
        # Drain the live-details refresh event emitted when Bob read while Carol is offline.
        bob_read_evt = _receive_until_type(ws_alice, "message_receipt_updated")
        assert bob_read_evt["payload"]["updates"][0]["receipt_status"] == "sent"

        # Before Carol leaves, aggregate is still "sent" because Carol is offline.
        msgs_before = _list_messages(tc, alice, conv_id)
        msg1_before = next(m for m in msgs_before if m["id"] == msg1["id"])
        assert msg1_before["receipt_status"] == "sent"

        # Unread Carol leaves -> only Bob remains in E(m1), and Bob already read it -> "read"!
        _leave_group(tc, carol, conv_id)
        evt = _receive_until_type(ws_alice, "message_receipt_updated")
        assert any(
            u["message_id"] == msg1["id"] and u["receipt_status"] == "read"
            for u in evt["payload"]["updates"]
        )

        details_1 = _get_message_details(tc, alice, conv_id, str(msg1["id"])).json()
        assert details_1["receipt_status"] == "read"
        assert [r["user_id"] for r in details_1["read_by"]] == [_user_id(bob)]
        assert details_1["unread_by"] == []

        # Re-add Carol, send msg2 while Carol is offline -> stays "sent".
        # Remove Carol -> Bob has only delivered (not read), wait: let's add Dave too.
        _add_group_members(tc, alice, conv_id, [_user_id(carol)])
        msg2 = _send_message(tc, alice, conv_id, "Delivered after Carol removed")
        assert msg2["receipt_status"] == "sent"
        _remove_group_member(tc, alice, conv_id, _user_id(carol))

        evt2 = _receive_until_type(ws_alice, "message_receipt_updated")
        assert any(
            u["message_id"] == msg2["id"] and u["receipt_status"] == "delivered"
            for u in evt2["payload"]["updates"]
        )


def test_group_solo_member_and_zero_eligible_stay_non_read(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="solo_alice", email="sa@ex.com")
    bob = _register_user(tc, display_name="Bob", username="solo_bob", email="sb@ex.com")
    group = _create_group(tc, alice, name="Two Then One", member_ids=[_user_id(bob)])
    conv_id = str(group["id"])

    msg_before_leave = _send_message(tc, alice, conv_id, "Bob never read this")
    assert msg_before_leave["receipt_status"] == "sent"

    # Bob leaves before reading -> 0 eligible active members remain.
    _leave_group(tc, bob, conv_id)

    msgs_after = _list_messages(tc, alice, conv_id)
    assert (
        next(m for m in msgs_after if m["id"] == msg_before_leave["id"])["receipt_status"] == "sent"
    )

    solo_details = _get_message_details(tc, alice, conv_id, str(msg_before_leave["id"])).json()
    assert solo_details["receipt_status"] == "sent"
    assert solo_details["read_by"] == []
    assert solo_details["unread_by"] == []

    # Send a new message in the 1-member solo group -> stays "sent".
    solo_msg = _send_message(tc, alice, conv_id, "Solo message")
    assert solo_msg["receipt_status"] == "sent"
    solo_msg_details = _get_message_details(tc, alice, conv_id, str(solo_msg["id"])).json()
    assert solo_msg_details["receipt_status"] == "sent"
    assert solo_msg_details["read_by"] == []
    assert solo_msg_details["unread_by"] == []


def test_group_post_send_joiner_and_absence_gap_excluded(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="gap_alice", email="gap_a@ex.com")
    bob = _register_user(tc, display_name="Bob", username="gap_bob", email="gap_b@ex.com")
    carol = _register_user(tc, display_name="Carol", username="gap_carol", email="gap_c@ex.com")
    dave = _register_user(tc, display_name="Dave", username="gap_dave", email="gap_d@ex.com")
    group = _create_group(
        tc,
        alice,
        name="Gap Group",
        member_ids=[_user_id(bob), _user_id(carol)],
    )
    conv_id = str(group["id"])

    # Carol leaves before gap_msg is sent.
    _leave_group(tc, carol, conv_id)
    gap_msg = _send_message(tc, alice, conv_id, "During Carol absence")

    # Add post-send joiner Dave and re-add Carol.
    _add_group_members(tc, alice, conv_id, [_user_id(dave), _user_id(carol)])

    # Only Bob is eligible for gap_msg; Bob reads it -> gap_msg becomes "read" even though
    # neither Carol nor Dave read it.
    _mark_read(tc, bob, conv_id, last_read_seq=int(gap_msg["seq"]))
    details = _get_message_details(tc, alice, conv_id, str(gap_msg["id"])).json()
    assert details["receipt_status"] == "read"
    assert [r["user_id"] for r in details["read_by"]] == [_user_id(bob)]
    assert details["unread_by"] == []


def test_group_message_details_auth_errors_and_rate_limit(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, limiter = env
    alice = _register_user(tc, display_name="Alice", username="auth_alice", email="au_a@ex.com")
    bob = _register_user(tc, display_name="Bob", username="auth_bob", email="au_b@ex.com")
    outsider = _register_user(tc, display_name="Out", username="auth_out", email="au_o@ex.com")
    group = _create_group(tc, alice, name="Auth Group", member_ids=[_user_id(bob)])
    conv_id = str(group["id"])
    dm = _open_dm(tc, alice, _user_id(bob))
    dm_id = str(dm["id"])

    grp_msg = _send_message(tc, alice, conv_id, "Secret stats")
    del_msg = _send_message(tc, alice, conv_id, "Will delete")
    dm_msg = _send_message(tc, alice, dm_id, "DM msg")

    del_resp = tc.delete(
        f"/api/v1/conversations/{conv_id}/messages/{del_msg['id']}",
        headers=_auth_headers(alice),
    )
    assert del_resp.status_code == 200

    # Non-sender active member -> 403 message_details_forbidden
    r_non_sender = _get_message_details(tc, bob, conv_id, str(grp_msg["id"]))
    assert r_non_sender.status_code == 403
    assert r_non_sender.json()["error"]["code"] == "message_details_forbidden"

    # Non-member -> 404 conversation_unavailable
    r_outsider = _get_message_details(tc, outsider, conv_id, str(grp_msg["id"]))
    assert r_outsider.status_code == 404
    assert r_outsider.json()["error"]["code"] == "conversation_unavailable"

    # DM -> 404 conversation_unavailable
    r_dm = _get_message_details(tc, alice, dm_id, str(dm_msg["id"]))
    assert r_dm.status_code == 404
    assert r_dm.json()["error"]["code"] == "conversation_unavailable"

    # Deleted message -> 409 message_already_deleted
    r_deleted = _get_message_details(tc, alice, conv_id, str(del_msg["id"]))
    assert r_deleted.status_code == 409
    assert r_deleted.json()["error"]["code"] == "message_already_deleted"

    # Departed sender -> 404 conversation_unavailable
    _leave_group(tc, alice, conv_id)
    r_departed = _get_message_details(tc, alice, conv_id, str(grp_msg["id"]))
    assert r_departed.status_code == 404
    assert r_departed.json()["error"]["code"] == "conversation_unavailable"

    # Rate limit 30/60s -> 429 rate_limited
    group2 = _create_group(tc, bob, name="RL Group", member_ids=[_user_id(outsider)])
    g2_id = str(group2["id"])
    g2_msg = _send_message(tc, bob, g2_id, "Rate limit me")
    limiter.reset_all()
    for _ in range(30):
        ok_resp = _get_message_details(tc, bob, g2_id, str(g2_msg["id"]))
        assert ok_resp.status_code == 200
    limited_resp = _get_message_details(tc, bob, g2_id, str(g2_msg["id"]))
    assert limited_resp.status_code == 429
    assert limited_resp.json()["error"]["code"] == "rate_limited"


# ---------------------------------------------------------------------------
# US3 (US-14): Direct Message Header & Participant Presence
# ---------------------------------------------------------------------------


def _get_conversation(
    tc: TestClient,
    auth_payload: dict[str, Any],
    conversation_id: str,
) -> dict[str, Any]:
    resp = tc.get(
        f"/api/v1/conversations/{conversation_id}",
        headers=_auth_headers(auth_payload),
    )
    assert resp.status_code == 200, resp.text
    return resp.json()  # type: ignore[no-any-return]


def _list_conversations(
    tc: TestClient,
    auth_payload: dict[str, Any],
) -> list[dict[str, Any]]:
    resp = tc.get(
        "/api/v1/conversations",
        headers=_auth_headers(auth_payload),
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["items"]  # type: ignore[no-any-return]


def _search_combined(
    tc: TestClient,
    auth_payload: dict[str, Any],
    q: str,
) -> dict[str, Any]:
    resp = tc.get(
        "/api/v1/search",
        params={"q": q},
        headers=_auth_headers(auth_payload),
    )
    assert resp.status_code == 200, resp.text
    return resp.json()  # type: ignore[no-any-return]


def _logout(tc: TestClient, auth_payload: dict[str, Any]) -> None:
    resp = tc.post(
        "/api/v1/auth/logout",
        json={"refresh_token": auth_payload["refresh_token"]},
    )
    assert resp.status_code in (200, 204), resp.text


def _login(tc: TestClient, identifier: str, password: str = "ValidPass123!") -> dict[str, Any]:
    resp = tc.post(
        "/api/v1/auth/login",
        json={"identifier": identifier, "password": password},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()  # type: ignore[no-any-return]


def test_dm_presence_brand_new_offline_online_and_multi_session_stability(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="pres_alice", email="pa@ex.com")
    bob = _register_user(tc, display_name="Bob", username="pres_bob", email="pb@ex.com")
    bob_id = _user_id(bob)
    dm = _open_dm(tc, alice, bob_id)
    conv_id = str(dm["id"])

    # Brand-new user Bob has never disconnected -> offline with last_seen_at: null.
    initial_detail = _get_conversation(tc, alice, conv_id)
    assert initial_detail["partner_presence"] == {"is_online": False, "last_seen_at": None}

    initial_list = _list_conversations(tc, alice)
    assert initial_list[0]["partner_presence"] == {"is_online": False, "last_seen_at": None}

    initial_search = _search_combined(tc, alice, "pres_bob")
    assert initial_search["conversations"][0]["partner_presence"] == {
        "is_online": False,
        "last_seen_at": None,
    }

    # Open DM as Alice via WS and connect Bob with 2 separate sessions.
    bob_session_2 = _login(tc, "pres_bob")
    alice_t = _issue_ticket(tc, alice)
    with tc.websocket_connect(
        f"/api/v1/ws?ticket={alice_t}", headers={"origin": ALLOWED_ORIGIN}
    ) as ws_alice:
        assert ws_alice.receive_json()["type"] == "connected"

        # Bob session 1 connects -> 0 -> 1 triggers live presence_updated online.
        bob_t1 = _issue_ticket(tc, bob)
        with tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_t1}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_bob_1:
            assert ws_bob_1.receive_json()["type"] == "connected"
            online_evt = _receive_until_type(ws_alice, "presence_updated")
            assert online_evt["v"] == 1
            assert online_evt["payload"] == {
                "user_id": bob_id,
                "presence": {"is_online": True, "last_seen_at": None},
            }

            assert _get_conversation(tc, alice, conv_id)["partner_presence"] == {
                "is_online": True,
                "last_seen_at": None,
            }

            # Bob session 2 connects while session 1 is active.
            bob_t2 = _issue_ticket(tc, bob_session_2)
            ws_bob_2_ctx = tc.websocket_connect(
                f"/api/v1/ws?ticket={bob_t2}", headers={"origin": ALLOWED_ORIGIN}
            )
            ws_bob_2 = ws_bob_2_ctx.__enter__()
            assert ws_bob_2.receive_json()["type"] == "connected"

        # Session 1 has now exited its context manager while session 2 stays active.
        try:
            still_online = _get_conversation(tc, alice, conv_id)["partner_presence"]
            assert still_online == {"is_online": True, "last_seen_at": None}

            # Close session 2 and wait for the server to process disconnect before
            # TestClient's ExitStack cancels the WebSocket task.
            ws_bob_2.close()
            offline_evt = _receive_until_type(ws_alice, "presence_updated")
        finally:
            ws_bob_2_ctx.__exit__(None, None, None)

        assert offline_evt["payload"]["user_id"] == bob_id
        assert offline_evt["payload"]["presence"]["is_online"] is False
        persisted_ts = offline_evt["payload"]["presence"]["last_seen_at"]
        assert persisted_ts is not None

        detail_after_close = _get_conversation(tc, alice, conv_id)
        assert detail_after_close["partner_presence"] == {
            "is_online": False,
            "last_seen_at": persisted_ts,
        }


def test_dm_presence_logout_triggers_centralized_offline_callback(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="lo_alice", email="loa@ex.com")
    bob = _register_user(tc, display_name="Bob", username="lo_bob", email="lob@ex.com")
    bob_id = _user_id(bob)
    dm = _open_dm(tc, alice, bob_id)
    conv_id = str(dm["id"])

    alice_t = _issue_ticket(tc, alice)
    bob_t = _issue_ticket(tc, bob)
    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_bob,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"
        _receive_until_type(ws_alice, "presence_updated")

        # Bob signs out via REST logout -> broker disconnects socket -> offline callback fires.
        _logout(tc, bob)

        offline_evt = _receive_until_type(ws_alice, "presence_updated")
        assert offline_evt["payload"]["user_id"] == bob_id
        assert offline_evt["payload"]["presence"]["is_online"] is False
        last_seen = offline_evt["payload"]["presence"]["last_seen_at"]
        assert last_seen is not None

        assert _get_conversation(tc, alice, conv_id)["partner_presence"] == {
            "is_online": False,
            "last_seen_at": last_seen,
        }


def test_dm_presence_bidirectional_block_suppression_and_mutual_unblock(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="pb_alice", email="pba@ex.com")
    bob = _register_user(tc, display_name="Bob", username="pb_bob", email="pbb@ex.com")
    alice_id = _user_id(alice)
    bob_id = _user_id(bob)
    dm = _open_dm(tc, alice, bob_id)
    conv_id = str(dm["id"])

    alice_t = _issue_ticket(tc, alice)
    bob_t = _issue_ticket(tc, bob)
    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_bob,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"
        _receive_until_type(ws_alice, "presence_updated")

        # Alice blocks Bob -> both receive presence: null with zero block-named fields.
        _block_user(tc, alice, bob_id)
        a_hide = _receive_until_type(ws_alice, "presence_updated")
        b_hide = _receive_until_type(ws_bob, "presence_updated")
        assert a_hide["payload"] == {"user_id": bob_id, "presence": None}
        assert b_hide["payload"] == {"user_id": alice_id, "presence": None}
        assert "block" not in str(b_hide).lower()

        assert _get_conversation(tc, alice, conv_id)["partner_presence"] is None
        assert _get_conversation(tc, bob, conv_id)["partner_presence"] is None

        # Mutual block: Bob also blocks Alice (drain the redundant null presence events).
        _block_user(tc, bob, alice_id)
        assert _receive_until_type(ws_alice, "presence_updated")["payload"]["presence"] is None
        assert _receive_until_type(ws_bob, "presence_updated")["payload"]["presence"] is None
        # Alice unblocks Bob while reverse block (Bob -> Alice) still exists -> stays null!
        _unblock_user(tc, alice, bob_id)
        assert _get_conversation(tc, alice, conv_id)["partner_presence"] is None
        assert _get_conversation(tc, bob, conv_id)["partner_presence"] is None

        # Bob unblocks Alice -> no block remains -> presence restores live for both!
        _unblock_user(tc, bob, alice_id)
        a_restore = _receive_until_type(ws_alice, "presence_updated")
        b_restore = _receive_until_type(ws_bob, "presence_updated")
        assert a_restore["payload"] == {
            "user_id": bob_id,
            "presence": {"is_online": True, "last_seen_at": None},
        }
        assert b_restore["payload"] == {
            "user_id": alice_id,
            "presence": {"is_online": True, "last_seen_at": None},
        }
        assert _get_conversation(tc, alice, conv_id)["partner_presence"] == {
            "is_online": True,
            "last_seen_at": None,
        }


def test_group_conversations_always_expose_null_partner_presence(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="pg_alice", email="pga@ex.com")
    bob = _register_user(tc, display_name="Bob", username="pg_bob", email="pgb@ex.com")
    group = _create_group(tc, alice, name="No Presence Group", member_ids=[_user_id(bob)])
    conv_id = str(group["id"])

    assert _get_conversation(tc, alice, conv_id)["partner_presence"] is None
    assert _list_conversations(tc, alice)[0]["partner_presence"] is None


def test_shared_group_receipts_and_details_continue_under_block(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="blk_g_a", email="bga@ex.com")
    bob = _register_user(tc, display_name="Bob", username="blk_g_b", email="bgb@ex.com")
    group = _create_group(tc, alice, name="Shared Blocked Group", member_ids=[_user_id(bob)])
    conv_id = str(group["id"])

    _block_user(tc, alice, _user_id(bob))

    msg = _send_message(tc, alice, conv_id, "Still visible in shared group")
    _mark_read(tc, bob, conv_id, last_read_seq=int(msg["seq"]))

    details = _get_message_details(tc, alice, conv_id, str(msg["id"])).json()
    assert details["receipt_status"] == "read"
    assert [r["user_id"] for r in details["read_by"]] == [_user_id(bob)]
    assert details["unread_by"] == []


# ---------------------------------------------------------------------------
# US4 (US-36): Live Typing Indicators in Direct Messages and Groups
# ---------------------------------------------------------------------------


def _send_typing(ws: Any, conversation_id: str, *, active: bool) -> None:
    ws.send_json(
        {
            "v": 1,
            "type": "typing_start" if active else "typing_stop",
            "payload": {"conversation_id": conversation_id},
        }
    )


def _assert_no_ws_event(ws: Any, expected_type: str, timeout_seconds: float = 0.25) -> None:
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        future = executor.submit(ws.receive_json)
        try:
            event = future.result(timeout=timeout_seconds)
        except FuturesTimeoutError:
            return
        if event.get("type") == expected_type:
            raise AssertionError(f"Unexpected WS event {expected_type!r}: {event}")
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


def test_dm_typing_live_start_stop_send_and_display_name_update(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alex", username="typ_alice", email="ta@ex.com")
    bob = _register_user(tc, display_name="Bob", username="typ_bob", email="tb@ex.com")
    alice_id = _user_id(alice)
    dm = _open_dm(tc, alice, _user_id(bob))
    conv_id = str(dm["id"])

    alice_t = _issue_ticket(tc, alice)
    bob_t = _issue_ticket(tc, bob)
    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_bob,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"

        # Alex starts typing -> Bob receives typing_updated with Alex's display_name.
        _send_typing(ws_alice, conv_id, active=True)
        start_evt = _receive_until_type(ws_bob, "typing_updated")
        assert start_evt["v"] == 1
        assert start_evt["payload"] == {
            "conversation_id": conv_id,
            "typers": [{"user_id": alice_id, "display_name": "Alex"}],
        }

        # Alex stops typing -> Bob receives empty typers list.
        _send_typing(ws_alice, conv_id, active=False)
        stop_evt = _receive_until_type(ws_bob, "typing_updated")
        assert stop_evt["payload"] == {"conversation_id": conv_id, "typers": []}

        # Alex updates display_name -> subsequent typing_start carries updated name.
        _update_display_name(tc, alice, "Alexander")
        _send_typing(ws_alice, conv_id, active=True)
        renamed_evt = _receive_until_type(ws_bob, "typing_updated")
        assert renamed_evt["payload"] == {
            "conversation_id": conv_id,
            "typers": [{"user_id": alice_id, "display_name": "Alexander"}],
        }

        # Sending a message clears typing immediately.
        _send_message(tc, alice, conv_id, "Finished typing!")
        cleared_evt = _receive_until_type(ws_bob, "typing_updated")
        assert cleared_evt["payload"] == {"conversation_id": conv_id, "typers": []}


def test_group_typing_ordering_and_clear_on_leave_remove_and_disconnect(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="gt_a", email="gta@ex.com")
    bob = _register_user(tc, display_name="Bob", username="gt_b", email="gtb@ex.com")
    carol = _register_user(tc, display_name="Carol", username="gt_c", email="gtc@ex.com")
    dave = _register_user(tc, display_name="Dave", username="gt_d", email="gtd@ex.com")
    group = _create_group(
        tc,
        alice,
        name="Typing Group",
        member_ids=[_user_id(bob), _user_id(carol), _user_id(dave)],
    )
    conv_id = str(group["id"])

    alice_t = _issue_ticket(tc, alice)
    bob_t = _issue_ticket(tc, bob)
    carol_t = _issue_ticket(tc, carol)
    dave_t = _issue_ticket(tc, dave)
    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_bob,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={carol_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_carol,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"
        assert ws_carol.receive_json()["type"] == "connected"

        # 1 typer -> Bob.
        _send_typing(ws_bob, conv_id, active=True)
        e1 = _receive_until_type(ws_alice, "typing_updated")
        assert [t["display_name"] for t in e1["payload"]["typers"]] == ["Bob"]

        # 2 typers -> deterministic started_at_utc order: [Bob, Carol].
        _send_typing(ws_carol, conv_id, active=True)
        e2 = _receive_until_type(ws_alice, "typing_updated")
        assert [t["display_name"] for t in e2["payload"]["typers"]] == ["Bob", "Carol"]

        # 3 typers -> connect Dave, start typing, then close Dave's socket to test disconnect.
        ws_dave_ctx = tc.websocket_connect(
            f"/api/v1/ws?ticket={dave_t}", headers={"origin": ALLOWED_ORIGIN}
        )
        ws_dave = ws_dave_ctx.__enter__()
        try:
            assert ws_dave.receive_json()["type"] == "connected"
            _send_typing(ws_dave, conv_id, active=True)
            e3 = _receive_until_type(ws_alice, "typing_updated")
            assert [t["display_name"] for t in e3["payload"]["typers"]] == [
                "Bob",
                "Carol",
                "Dave",
            ]
            ws_dave.close()
            e_disc = _receive_until_type(ws_alice, "typing_updated")
            assert [t["display_name"] for t in e_disc["payload"]["typers"]] == ["Bob", "Carol"]
        finally:
            ws_dave_ctx.__exit__(None, None, None)

        # Carol leaves voluntarily -> cleared immediately.
        _leave_group(tc, carol, conv_id)
        e_leave = _receive_until_type(ws_alice, "typing_updated")
        assert [t["display_name"] for t in e_leave["payload"]["typers"]] == ["Bob"]

        # Departed member Carol silently rejected if she tries to emit typing_start.
        _send_typing(ws_carol, conv_id, active=True)
        _assert_no_ws_event(ws_alice, "typing_updated", timeout_seconds=0.2)

        # Bob removed by admin Alice -> cleared immediately.
        _remove_group_member(tc, alice, conv_id, _user_id(bob))
        e_rem = _receive_until_type(ws_alice, "typing_updated")
        assert e_rem["payload"]["typers"] == []


def test_dm_typing_blocked_suppression_and_mid_typing_block_clear(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="tb_a", email="tba@ex.com")
    bob = _register_user(tc, display_name="Bob", username="tb_b", email="tbb@ex.com")
    bob_id = _user_id(bob)
    dm = _open_dm(tc, alice, bob_id)
    conv_id = str(dm["id"])

    alice_t = _issue_ticket(tc, alice)
    bob_t = _issue_ticket(tc, bob)
    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_bob,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"

        # Bob is actively typing when Alice blocks him -> cleared live for both.
        _send_typing(ws_bob, conv_id, active=True)
        assert len(_receive_until_type(ws_alice, "typing_updated")["payload"]["typers"]) == 1

        _block_user(tc, alice, bob_id)
        clear_a = _receive_until_type(ws_alice, "typing_updated")
        clear_b = _receive_until_type(ws_bob, "typing_updated")
        assert clear_a["payload"] == {"conversation_id": conv_id, "typers": []}
        assert clear_b["payload"] == {"conversation_id": conv_id, "typers": []}
        assert "block" not in str(clear_a).lower()
        assert "block" not in str(clear_b).lower()

        # While blocked, typing frames from either side are silently dropped.
        _send_typing(ws_bob, conv_id, active=True)
        _assert_no_ws_event(ws_alice, "typing_updated", timeout_seconds=0.2)
        _send_typing(ws_alice, conv_id, active=True)
        _assert_no_ws_event(ws_bob, "typing_updated", timeout_seconds=0.2)


def test_typing_throttle_drops_excess_without_closing_socket(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="thr_a", email="thra@ex.com")
    bob = _register_user(tc, display_name="Bob", username="thr_b", email="thrb@ex.com")
    dm = _open_dm(tc, alice, _user_id(bob))
    conv_id = str(dm["id"])

    alice_t = _issue_ticket(tc, alice)
    bob_t = _issue_ticket(tc, bob)
    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_bob,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"

        # Send 20 rapid typing_start frames (exceeding 15/10s typing throttle,
        # staying below MAX_CLIENT_FRAMES_PER_WINDOW = 40).
        for _ in range(20):
            _send_typing(ws_alice, conv_id, active=True)

        # Socket must stay open and respond to ping -> pong.
        ws_alice.send_json({"v": 1, "type": "ping"})
        pong = _receive_until_type(ws_alice, "pong")
        assert pong["type"] == "pong"


def test_typing_ttl_auto_expiry_clears_indicator(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    app, tc, _ = env
    # Speed up TTL strictly on the tracker instance for deterministic test speed.
    app.state.typing_tracker._ttl_seconds = 0.25

    alice = _register_user(tc, display_name="Alice", username="ttl_a", email="ttla@ex.com")
    bob = _register_user(tc, display_name="Bob", username="ttl_b", email="ttlb@ex.com")
    dm = _open_dm(tc, alice, _user_id(bob))
    conv_id = str(dm["id"])

    alice_t = _issue_ticket(tc, alice)
    bob_t = _issue_ticket(tc, bob)
    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_bob,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"

        _send_typing(ws_alice, conv_id, active=True)
        start_evt = _receive_until_type(ws_bob, "typing_updated")
        assert len(start_evt["payload"]["typers"]) == 1

        # Without sending typing_stop, TTL expires and broadcasts typers: [].
        expired_evt = _receive_until_type(ws_bob, "typing_updated", timeout_seconds=2.0)
        assert expired_evt["payload"] == {"conversation_id": conv_id, "typers": []}


def test_message_created_snapshot_populates_live_partner_presence(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="snap_a", email="snapa@ex.com")
    bob = _register_user(tc, display_name="Bob", username="snap_b", email="snapb@ex.com")
    dm = _open_dm(tc, alice, _user_id(bob))
    conv_id = str(dm["id"])

    alice_t = _issue_ticket(tc, alice)
    bob_t = _issue_ticket(tc, bob)
    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_t}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_bob,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"

        _send_message(tc, alice, conv_id, "hello live presence")
        alice_evt = _receive_until_type(ws_alice, "message_created")
        bob_evt = _receive_until_type(ws_bob, "message_created")

        assert alice_evt["payload"]["conversation"]["partner_presence"] == {
            "is_online": True,
            "last_seen_at": None,
        }
        assert bob_evt["payload"]["conversation"]["partner_presence"] == {
            "is_online": True,
            "last_seen_at": None,
        }

        # Block bob -> isolated send must emit partner_presence: null.
        block_resp = tc.put(
            f"/api/v1/blocks/{_user_id(bob)}",
            headers=_auth_headers(alice),
        )
        assert block_resp.status_code in (200, 204), block_resp.text

        _send_message(tc, bob, conv_id, "blocked send")
        blocked_evt = _receive_until_type(ws_bob, "message_created")
        assert blocked_evt["payload"]["conversation"]["partner_presence"] is None


def test_blocked_dm_excluded_from_delivery_catchup_and_read_receipts(
    env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = env
    alice = _register_user(tc, display_name="Alice", username="blkr_a", email="blkra@ex.com")
    bob = _register_user(tc, display_name="Bob", username="blkr_b", email="blkrb@ex.com")
    dm = _open_dm(tc, alice, _user_id(bob))
    conv_id = str(dm["id"])

    # Send while bob is offline -> stays at "sent".
    sent_msg = _send_message(tc, alice, conv_id, "pre-block offline msg")
    msg_id = str(sent_msg["id"])
    msg_seq = int(sent_msg["seq"])
    assert sent_msg["receipt_status"] == "sent"

    # Alice blocks bob before bob connects or reads.
    block_resp = tc.put(f"/api/v1/blocks/{_user_id(bob)}", headers=_auth_headers(alice))
    assert block_resp.status_code in (200, 204), block_resp.text

    # Bob connects WS -> delivery catch-up must NOT advance the blocked DM message.
    bob_t = _issue_ticket(tc, bob)
    with tc.websocket_connect(
        f"/api/v1/ws?ticket={bob_t}", headers={"origin": ALLOWED_ORIGIN}
    ) as ws_bob:
        assert ws_bob.receive_json()["type"] == "connected"

        # Mark conversation read while blocked -> must NOT advance receipt_status.
        read_resp = tc.post(
            f"/api/v1/conversations/{conv_id}/read",
            json={"last_read_seq": msg_seq},
            headers=_auth_headers(bob),
        )
        assert read_resp.status_code == 200, read_resp.text

    msgs_while_blocked = tc.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth_headers(alice),
    )
    assert msgs_while_blocked.status_code == 200
    target = next(m for m in msgs_while_blocked.json()["items"] if m["id"] == msg_id)
    assert target["receipt_status"] == "sent"

    # Unblock -> bob reconnects -> pre-block message advances to "delivered".
    unblock_resp = tc.delete(f"/api/v1/blocks/{_user_id(bob)}", headers=_auth_headers(alice))
    assert unblock_resp.status_code in (200, 204), unblock_resp.text

    bob_t2 = _issue_ticket(tc, bob)
    with tc.websocket_connect(
        f"/api/v1/ws?ticket={bob_t2}", headers={"origin": ALLOWED_ORIGIN}
    ) as ws_bob2:
        assert ws_bob2.receive_json()["type"] == "connected"

    msgs_after_unblock = tc.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth_headers(alice),
    )
    assert msgs_after_unblock.status_code == 200
    target_after = next(m for m in msgs_after_unblock.json()["items"] if m["id"] == msg_id)
    assert target_after["receipt_status"] == "delivered"
