from __future__ import annotations

import logging
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.config import Settings
from app.core.logging import JsonFormatter
from app.core.rate_limit import (
    MESSAGE_DELETE_USER_RULE,
    MESSAGE_EDIT_USER_RULE,
    MESSAGE_SEARCH_USER_RULE,
    InMemoryRateLimiter,
)
from app.main import create_app
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender
from app.modules.conversations.application.service import ConversationsService
from app.modules.conversations.domain.entities import ParticipantVisibility
from app.modules.messaging.application.service import MessagingService
from app.modules.messaging.domain.entities import DELETED_MESSAGE_PLACEHOLDER
from app.modules.messaging.domain.errors import MessageModificationForbiddenError
from app.modules.messaging.infrastructure.models import MessageModel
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
    password: str = "Strong!Pass1",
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
    data: dict[str, Any] = resp.json()
    return data


def _auth_headers(session: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {session['access_token']}"}


async def _open_dm(
    client: httpx.AsyncClient,
    initiator: dict[str, Any],
    recipient: dict[str, Any],
) -> str:
    resp = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": recipient["user"]["id"]},
        headers=_auth_headers(initiator),
    )
    assert resp.status_code in {200, 201}, resp.text
    return str(resp.json()["conversation"]["id"])


async def _send_message(
    client: httpx.AsyncClient,
    sender: dict[str, Any],
    conversation_id: str,
    body: str,
) -> dict[str, Any]:
    resp = await client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"body": body},
        headers=_auth_headers(sender),
    )
    assert resp.status_code == 201, resp.text
    data: dict[str, Any] = resp.json()
    return data


async def _set_message_created_at(
    db_session: AsyncSession,
    message_id: str,
    created_at: datetime,
) -> None:
    await db_session.execute(
        update(MessageModel)
        .where(MessageModel.id == UUID(message_id))
        .values(created_at=created_at)
    )
    await db_session.commit()


async def _truncate_db(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.execute(text(TRUNCATE_SQL))


def _call_portal(tc: TestClient, func: Any, *args: Any) -> Any:
    assert tc.portal is not None
    return tc.portal.call(func, *args)


def _sync_register(
    tc: TestClient,
    *,
    display_name: str,
    username: str,
    email: str,
    password: str = "Strong!Pass1",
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
    data: dict[str, Any] = resp.json()
    return data


def _issue_ticket(tc: TestClient, access_token: str) -> str:
    resp = tc.post(
        "/api/v1/auth/ws-ticket",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert resp.status_code == 200, resp.text
    return str(resp.json()["ticket"])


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


# ---------------------------------------------------------------------------
# US-31 (Phase 3): PATCH /api/v1/conversations/{conversation_id}/messages/{message_id}
# ---------------------------------------------------------------------------


async def test_edit_message_valid_updates_body_sets_edited_at_and_keeps_chronology(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    caplog: pytest.LogCaptureFixture,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Vance",
        username="alice_ed1",
        email="alice_ed1@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Martin",
        username="bob_ed1",
        email="bob_ed1@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    first = await _send_message(client, alice, conv_id, "Original first message")
    second = await _send_message(client, bob, conv_id, "Reply from Bob")

    secret_edited = "private-edited-secret-884422"
    raw_new = f"  Updated *literal* https://example.com {secret_edited}\nline 2 ✨  "
    expected_new = f"Updated *literal* https://example.com {secret_edited}\nline 2 ✨"

    formatter = JsonFormatter()
    with caplog.at_level(logging.INFO):
        resp = await client.patch(
            f"/api/v1/conversations/{conv_id}/messages/{first['id']}",
            json={"body": raw_new},
            headers=_auth_headers(alice),
        )

    assert resp.status_code == 200, resp.text
    assert resp.headers.get("cache-control") == "no-store"
    edited = resp.json()
    assert edited["id"] == first["id"]
    assert edited["seq"] == first["seq"]
    assert edited["conversation_id"] == conv_id
    assert edited["sender_id"] == alice["user"]["id"]
    assert edited["sender_display_name"] == "Alice Vance"
    assert edited["body"] == expected_new
    assert edited["created_at"] == first["created_at"]
    assert edited["edited_at"] is not None
    assert datetime.fromisoformat(edited["edited_at"]) >= datetime.fromisoformat(
        first["created_at"]
    )
    assert edited["is_deleted"] is False
    assert edited["deleted_at"] is None
    assert edited["quoted_message"] is None

    # Message body must never appear in structured JSON logs.
    for record in caplog.records:
        assert secret_edited not in formatter.format(record)

    # Original chronological order is preserved.
    page = await client.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth_headers(bob),
    )
    assert page.status_code == 200
    items = page.json()["items"]
    assert [m["id"] for m in items] == [first["id"], second["id"]]
    assert items[0]["body"] == expected_new
    assert items[0]["edited_at"] == edited["edited_at"]
    assert items[0]["is_deleted"] is False

    # Non-latest edit leaves sidebar preview pointing at Bob's latest message.
    alice_convs = await client.get("/api/v1/conversations", headers=_auth_headers(alice))
    assert alice_convs.status_code == 200
    assert alice_convs.json()["items"][0]["last_message_preview"] == "Reply from Bob"


async def test_edit_message_identical_trimmed_text_is_noop(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Vance",
        username="alice_noop",
        email="alice_noop@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Martin",
        username="bob_noop",
        email="bob_noop@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    msg = await _send_message(client, alice, conv_id, "Exact text here")

    resp = await client.patch(
        f"/api/v1/conversations/{conv_id}/messages/{msg['id']}",
        json={"body": "  Exact text here  \n"},
        headers=_auth_headers(alice),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["body"] == "Exact text here"
    assert body["edited_at"] is None
    assert body["is_deleted"] is False


def test_edit_message_ws_broadcast_and_sidebar_preview_sync(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = ws_env
    alice = _sync_register(
        tc,
        display_name="Alice WS",
        username="alice_ws_ed",
        email="alice_ws_ed@example.com",
    )
    bob = _sync_register(
        tc,
        display_name="Bob WS",
        username="bob_ws_ed",
        email="bob_ws_ed@example.com",
    )
    dm_resp = tc.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": bob["user"]["id"]},
        headers=_auth_headers(alice),
    )
    assert dm_resp.status_code in {200, 201}
    conv_id = str(dm_resp.json()["conversation"]["id"])

    msg_resp = tc.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "First message"},
        headers=_auth_headers(alice),
    )
    assert msg_resp.status_code == 201
    msg1 = msg_resp.json()

    t_a1 = _issue_ticket(tc, alice["access_token"])
    t_a2 = _issue_ticket(tc, alice["access_token"])
    t_b = _issue_ticket(tc, bob["access_token"])

    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={t_a1}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_a1,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={t_a2}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_a2,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={t_b}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_b,
    ):
        assert ws_a1.receive_json()["type"] == "connected"
        assert ws_a2.receive_json()["type"] == "connected"
        assert ws_b.receive_json()["type"] == "connected"

        # Identical trimmed edit emits zero WS events.
        noop_resp = tc.patch(
            f"/api/v1/conversations/{conv_id}/messages/{msg1['id']}",
            json={"body": "  First message  "},
            headers=_auth_headers(alice),
        )
        assert noop_resp.status_code == 200
        assert noop_resp.json()["edited_at"] is None

        # Edit latest message -> WS event includes updated_preview.
        edit_resp = tc.patch(
            f"/api/v1/conversations/{conv_id}/messages/{msg1['id']}",
            json={"body": "Edited latest"},
            headers=_auth_headers(alice),
        )
        assert edit_resp.status_code == 200, edit_resp.text
        edited = edit_resp.json()

        for ws in (ws_a1, ws_a2, ws_b):
            evt = _receive_event(ws)
            assert evt["v"] == 1
            assert evt["type"] == "message_edited"
            payload = evt["payload"]
            assert payload["conversation_id"] == conv_id
            assert payload["message"]["id"] == msg1["id"]
            assert payload["message"]["seq"] == msg1["seq"]
            assert payload["message"]["body"] == "Edited latest"
            assert payload["message"]["edited_at"] == edited["edited_at"]
            assert payload["affected_reply_ids"] == []
            assert payload["updated_preview"] == "Edited latest"

        # Send a second message so msg1 is no longer the latest.
        msg2_resp = tc.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"body": "Second message"},
            headers=_auth_headers(bob),
        )
        assert msg2_resp.status_code == 201
        for ws in (ws_a1, ws_a2, ws_b):
            assert _receive_event(ws)["type"] == "message_created"

        # Edit older message -> WS event has updated_preview == None.
        older_edit = tc.patch(
            f"/api/v1/conversations/{conv_id}/messages/{msg1['id']}",
            json={"body": "Edited older"},
            headers=_auth_headers(alice),
        )
        assert older_edit.status_code == 200
        for ws in (ws_a1, ws_a2, ws_b):
            evt = _receive_event(ws)
            assert evt["type"] == "message_edited"
            assert evt["payload"]["message"]["body"] == "Edited older"
            assert evt["payload"]["updated_preview"] is None


@pytest.mark.parametrize(
    "invalid_body",
    ["", "   \n\t  ", "a" * 2001, "bad\x00char"],
)
async def test_edit_message_validation_rejects_invalid_body_and_preserves_prior_text(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    invalid_body: str,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Val",
        username="alice_val_ed",
        email="alice_val_ed@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Val",
        username="bob_val_ed",
        email="bob_val_ed@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    msg = await _send_message(client, alice, conv_id, "Keep me intact")

    resp = await client.patch(
        f"/api/v1/conversations/{conv_id}/messages/{msg['id']}",
        json={"body": invalid_body},
        headers=_auth_headers(alice),
    )
    assert resp.status_code == 422, resp.text
    assert resp.json()["error"]["code"] == "validation_error"

    page = await client.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth_headers(alice),
    )
    assert page.json()["items"][0]["body"] == "Keep me intact"
    assert page.json()["items"][0]["edited_at"] is None


async def test_edit_message_15_minute_window_and_non_extending_after_prior_edit(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Win",
        username="alice_win_ed",
        email="alice_win_ed@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Win",
        username="bob_win_ed",
        email="bob_win_ed@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    msg = await _send_message(client, alice, conv_id, "Sent at t=0")

    # Move created_at back 10 minutes -> edit succeeds.
    ten_min_ago = datetime.now(UTC) - timedelta(minutes=10)
    await _set_message_created_at(db_session, msg["id"], ten_min_ago)
    ok_resp = await client.patch(
        f"/api/v1/conversations/{conv_id}/messages/{msg['id']}",
        json={"body": "Edited at 10m"},
        headers=_auth_headers(alice),
    )
    assert ok_resp.status_code == 200, ok_resp.text
    assert ok_resp.json()["edited_at"] is not None

    # Move created_at back 14m55s (still within 15 min) -> edit succeeds.
    almost_expired = datetime.now(UTC) - timedelta(minutes=14, seconds=55)
    await _set_message_created_at(db_session, msg["id"], almost_expired)
    edge_ok = await client.patch(
        f"/api/v1/conversations/{conv_id}/messages/{msg['id']}",
        json={"body": "Edited near 15m"},
        headers=_auth_headers(alice),
    )
    assert edge_ok.status_code == 200, edge_ok.text

    # Move created_at back 15m02s (prior edit did NOT extend window) -> 409.
    expired = datetime.now(UTC) - timedelta(minutes=15, seconds=2)
    await _set_message_created_at(db_session, msg["id"], expired)
    expired_resp = await client.patch(
        f"/api/v1/conversations/{conv_id}/messages/{msg['id']}",
        json={"body": "Too late edit"},
        headers=_auth_headers(alice),
    )
    assert expired_resp.status_code == 409, expired_resp.text
    error = expired_resp.json()["error"]
    assert error["code"] == "message_window_expired"
    assert error["message"] == "The 15-minute window to edit or delete this message has passed."

    # Text remains the last valid edit.
    page = await client.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth_headers(alice),
    )
    assert page.json()["items"][0]["body"] == "Edited near 15m"


async def test_edit_message_non_author_and_blocked_dm_discreet_refusal(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Blk",
        username="alice_blk_ed",
        email="alice_blk_ed@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Blk",
        username="bob_blk_ed",
        email="bob_blk_ed@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    alice_msg = await _send_message(client, alice, conv_id, "Alice says hi")
    bob_msg = await _send_message(client, bob, conv_id, "Bob replies")

    # Non-author cannot edit Alice's message.
    non_author = await client.patch(
        f"/api/v1/conversations/{conv_id}/messages/{alice_msg['id']}",
        json={"body": "Hijacked"},
        headers=_auth_headers(bob),
    )
    assert non_author.status_code == 403, non_author.text
    assert non_author.json()["error"]["code"] == "message_modification_forbidden"
    assert non_author.json()["error"]["message"] == "This message cannot be modified."

    # Alice blocks Bob -> NEITHER Alice nor Bob can edit their own recent messages.
    blk_resp = await client.put(
        f"/api/v1/blocks/{bob['user']['id']}",
        headers=_auth_headers(alice),
    )
    assert blk_resp.status_code == 200, blk_resp.text

    for user, target_msg in ((alice, alice_msg), (bob, bob_msg)):
        resp = await client.patch(
            f"/api/v1/conversations/{conv_id}/messages/{target_msg['id']}",
            json={"body": "Should be rejected"},
            headers=_auth_headers(user),
        )
        assert resp.status_code == 403, resp.text
        err = resp.json()["error"]
        assert err["code"] == "message_modification_forbidden"
        assert err["message"] == "This message cannot be modified."
        assert "block" not in err["message"].lower()


async def test_edit_message_read_only_conversation_seam_refused(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice RO",
        username="alice_ro_ed",
        email="alice_ro_ed@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob RO",
        username="bob_ro_ed",
        email="bob_ro_ed@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    msg = await _send_message(client, alice, conv_id, "Before leaving")

    async def _fake_read_only_visibility(
        self: ConversationsService,
        *,
        current_user_id: UUID,
        raw_conversation_id: str,
    ) -> ParticipantVisibility:
        return ParticipantVisibility(
            conversation_id=UUID(raw_conversation_id),
            cleared_at=None,
            cleared_before_seq=None,
            is_read_only=True,
        )

    monkeypatch.setattr(
        ConversationsService,
        "get_participant_visibility",
        _fake_read_only_visibility,
    )

    service = MessagingService(session=db_session)
    with pytest.raises(MessageModificationForbiddenError):
        await service.edit_message(
            current_user_id=UUID(alice["user"]["id"]),
            raw_conversation_id=conv_id,
            raw_message_id=msg["id"],
            raw_body="Edit after leaving",
        )


async def test_edit_message_auth_isolation_and_not_found(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Iso",
        username="alice_iso_ed",
        email="alice_iso_ed@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Iso",
        username="bob_iso_ed",
        email="bob_iso_ed@example.com",
    )
    charlie = await _register_user(
        client,
        fake_email_sender,
        display_name="Charlie Iso",
        username="charlie_iso_ed",
        email="charlie_iso_ed@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    msg = await _send_message(client, alice, conv_id, "Secret message")

    # Unauthenticated -> 401.
    unauth = await client.patch(
        f"/api/v1/conversations/{conv_id}/messages/{msg['id']}",
        json={"body": "Nope"},
    )
    assert unauth.status_code == 401

    # Non-participant -> 404 conversation_unavailable.
    outsider = await client.patch(
        f"/api/v1/conversations/{conv_id}/messages/{msg['id']}",
        json={"body": "Nope"},
        headers=_auth_headers(charlie),
    )
    assert outsider.status_code == 404
    assert outsider.json()["error"]["code"] == "conversation_unavailable"

    # Malformed message id -> 404 message_not_found.
    bad_mid = await client.patch(
        f"/api/v1/conversations/{conv_id}/messages/not-a-uuid",
        json={"body": "Nope"},
        headers=_auth_headers(alice),
    )
    assert bad_mid.status_code == 404
    assert bad_mid.json()["error"]["code"] == "message_not_found"

    # Unknown message id -> 404 message_not_found.
    missing = await client.patch(
        f"/api/v1/conversations/{conv_id}/messages/{uuid4()}",
        json={"body": "Nope"},
        headers=_auth_headers(alice),
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "message_not_found"


async def test_edit_message_rate_limit_returns_429_with_retry_after(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice RL",
        username="alice_rl_ed",
        email="alice_rl_ed@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob RL",
        username="bob_rl_ed",
        email="bob_rl_ed@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    msg = await _send_message(client, alice, conv_id, "Rate limited msg")

    for i in range(MESSAGE_EDIT_USER_RULE.max_attempts):
        resp = await client.patch(
            f"/api/v1/conversations/{conv_id}/messages/{msg['id']}",
            json={"body": f"Edit attempt {i}"},
            headers=_auth_headers(alice),
        )
        assert resp.status_code == 200, resp.text

    throttled = await client.patch(
        f"/api/v1/conversations/{conv_id}/messages/{msg['id']}",
        json={"body": "One too many"},
        headers=_auth_headers(alice),
    )
    assert throttled.status_code == 429, throttled.text
    assert throttled.json()["error"]["code"] == "rate_limited"
    assert int(throttled.headers["retry-after"]) >= 1


# ---------------------------------------------------------------------------
# US-32 (Phase 4): DELETE /api/v1/conversations/{conversation_id}/messages/{message_id}
# ---------------------------------------------------------------------------


async def test_delete_message_valid_erases_body_and_sets_terminal_placeholder(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Del",
        username="alice_del1",
        email="alice_del1@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Del",
        username="bob_del1",
        email="bob_del1@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    first = await _send_message(client, alice, conv_id, "Original to delete")
    # Edit first so we verify deletion clears edited_at.
    edit_resp = await client.patch(
        f"/api/v1/conversations/{conv_id}/messages/{first['id']}",
        json={"body": "Edited before delete"},
        headers=_auth_headers(alice),
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["edited_at"] is not None

    resp = await client.delete(
        f"/api/v1/conversations/{conv_id}/messages/{first['id']}",
        headers=_auth_headers(alice),
    )
    assert resp.status_code == 200, resp.text
    assert resp.headers.get("cache-control") == "no-store"
    deleted = resp.json()
    assert deleted["id"] == first["id"]
    assert deleted["seq"] == first["seq"]
    assert deleted["conversation_id"] == conv_id
    assert deleted["body"] == DELETED_MESSAGE_PLACEHOLDER
    assert deleted["is_deleted"] is True
    assert deleted["deleted_at"] is not None

    # Physical body erasure and edited_at cleared in PostgreSQL (INV-2).
    row = (
        await db_session.execute(
            select(
                MessageModel.body,
                MessageModel.edited_at,
                MessageModel.deleted_at,
            ).where(MessageModel.id == UUID(first["id"]))
        )
    ).one()
    assert row.body == ""
    assert row.edited_at is None
    assert row.deleted_at is not None

    # Feed returns exact placeholder in same chronological position.
    page = await client.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth_headers(bob),
    )
    assert page.status_code == 200
    items = page.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == first["id"]
    assert items[0]["body"] == DELETED_MESSAGE_PLACEHOLDER
    assert items[0]["is_deleted"] is True
    assert items[0]["edited_at"] is None
    assert items[0]["deleted_at"] == deleted["deleted_at"]

    # Sidebar preview updated to neutral deleted placeholder with flag.
    for viewer in (alice, bob):
        convs = await client.get("/api/v1/conversations", headers=_auth_headers(viewer))
        assert convs.status_code == 200
        summary = convs.json()["items"][0]
        assert summary["last_message_preview"] == DELETED_MESSAGE_PLACEHOLDER
        assert summary["last_message_is_deleted"] is True


def test_delete_message_ws_broadcast_and_sidebar_preview_sync(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = ws_env
    alice = _sync_register(
        tc,
        display_name="Alice WS Del",
        username="alice_ws_del",
        email="alice_ws_del@example.com",
    )
    bob = _sync_register(
        tc,
        display_name="Bob WS Del",
        username="bob_ws_del",
        email="bob_ws_del@example.com",
    )
    dm_resp = tc.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": bob["user"]["id"]},
        headers=_auth_headers(alice),
    )
    assert dm_resp.status_code in {200, 201}
    conv_id = str(dm_resp.json()["conversation"]["id"])

    msg1 = tc.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "Older message"},
        headers=_auth_headers(alice),
    ).json()
    msg2 = tc.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "Latest message"},
        headers=_auth_headers(alice),
    ).json()

    t_a1 = _issue_ticket(tc, alice["access_token"])
    t_a2 = _issue_ticket(tc, alice["access_token"])
    t_b = _issue_ticket(tc, bob["access_token"])

    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={t_a1}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_a1,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={t_a2}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_a2,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={t_b}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_b,
    ):
        assert ws_a1.receive_json()["type"] == "connected"
        assert ws_a2.receive_json()["type"] == "connected"
        assert ws_b.receive_json()["type"] == "connected"

        # Delete older message -> updated_preview is None.
        del_old = tc.delete(
            f"/api/v1/conversations/{conv_id}/messages/{msg1['id']}",
            headers=_auth_headers(alice),
        )
        assert del_old.status_code == 200, del_old.text
        for ws in (ws_a1, ws_a2, ws_b):
            evt = _receive_event(ws)
            assert evt["v"] == 1
            assert evt["type"] == "message_deleted"
            payload = evt["payload"]
            assert payload["conversation_id"] == conv_id
            assert payload["message_id"] == msg1["id"]
            assert payload["seq"] == msg1["seq"]
            assert payload["deleted_placeholder"] == DELETED_MESSAGE_PLACEHOLDER
            assert payload["affected_reply_ids"] == []
            assert payload["updated_preview"] is None

        # Delete latest message -> updated_preview is deleted placeholder.
        del_latest = tc.delete(
            f"/api/v1/conversations/{conv_id}/messages/{msg2['id']}",
            headers=_auth_headers(alice),
        )
        assert del_latest.status_code == 200, del_latest.text
        for ws in (ws_a1, ws_a2, ws_b):
            evt = _receive_event(ws)
            assert evt["type"] == "message_deleted"
            payload = evt["payload"]
            assert payload["message_id"] == msg2["id"]
            assert payload["updated_preview"] == DELETED_MESSAGE_PLACEHOLDER


async def test_delete_message_terminal_lock_rejects_subsequent_edit_and_delete(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Term",
        username="alice_term",
        email="alice_term@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Term",
        username="bob_term",
        email="bob_term@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    msg = await _send_message(client, alice, conv_id, "Delete me once")

    first_del = await client.delete(
        f"/api/v1/conversations/{conv_id}/messages/{msg['id']}",
        headers=_auth_headers(alice),
    )
    assert first_del.status_code == 200

    second_del = await client.delete(
        f"/api/v1/conversations/{conv_id}/messages/{msg['id']}",
        headers=_auth_headers(alice),
    )
    assert second_del.status_code == 409, second_del.text
    assert second_del.json()["error"]["code"] == "message_already_deleted"

    edit_after_del = await client.patch(
        f"/api/v1/conversations/{conv_id}/messages/{msg['id']}",
        json={"body": "Try revive"},
        headers=_auth_headers(alice),
    )
    assert edit_after_del.status_code == 409, edit_after_del.text
    assert edit_after_del.json()["error"]["code"] == "message_already_deleted"


async def test_delete_message_15_minute_window_expiry(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Win Del",
        username="alice_win_del",
        email="alice_win_del@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Win Del",
        username="bob_win_del",
        email="bob_win_del@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    msg = await _send_message(client, alice, conv_id, "Too old to delete")

    expired = datetime.now(UTC) - timedelta(minutes=15, seconds=2)
    await _set_message_created_at(db_session, msg["id"], expired)

    resp = await client.delete(
        f"/api/v1/conversations/{conv_id}/messages/{msg['id']}",
        headers=_auth_headers(alice),
    )
    assert resp.status_code == 409, resp.text
    err = resp.json()["error"]
    assert err["code"] == "message_window_expired"
    assert err["message"] == "The 15-minute window to edit or delete this message has passed."

    # Original message text remains intact.
    page = await client.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth_headers(alice),
    )
    assert page.json()["items"][0]["body"] == "Too old to delete"
    assert page.json()["items"][0]["is_deleted"] is False


async def test_delete_message_non_author_and_blocked_dm_discreet_refusal(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Blk Del",
        username="alice_blk_del",
        email="alice_blk_del@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Blk Del",
        username="bob_blk_del",
        email="bob_blk_del@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    alice_msg = await _send_message(client, alice, conv_id, "Alice says hi")
    bob_msg = await _send_message(client, bob, conv_id, "Bob replies")

    non_author = await client.delete(
        f"/api/v1/conversations/{conv_id}/messages/{alice_msg['id']}",
        headers=_auth_headers(bob),
    )
    assert non_author.status_code == 403, non_author.text
    assert non_author.json()["error"]["code"] == "message_modification_forbidden"
    assert non_author.json()["error"]["message"] == "This message cannot be modified."

    blk_resp = await client.put(
        f"/api/v1/blocks/{bob['user']['id']}",
        headers=_auth_headers(alice),
    )
    assert blk_resp.status_code == 200, blk_resp.text

    for user, target_msg in ((alice, alice_msg), (bob, bob_msg)):
        resp = await client.delete(
            f"/api/v1/conversations/{conv_id}/messages/{target_msg['id']}",
            headers=_auth_headers(user),
        )
        assert resp.status_code == 403, resp.text
        err = resp.json()["error"]
        assert err["code"] == "message_modification_forbidden"
        assert err["message"] == "This message cannot be modified."
        assert "block" not in err["message"].lower()


async def test_delete_message_read_only_conversation_seam_refused(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice RO Del",
        username="alice_ro_del",
        email="alice_ro_del@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob RO Del",
        username="bob_ro_del",
        email="bob_ro_del@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    msg = await _send_message(client, alice, conv_id, "Before leaving")

    async def _fake_read_only_visibility(
        self: ConversationsService,
        *,
        current_user_id: UUID,
        raw_conversation_id: str,
    ) -> ParticipantVisibility:
        return ParticipantVisibility(
            conversation_id=UUID(raw_conversation_id),
            cleared_at=None,
            cleared_before_seq=None,
            is_read_only=True,
        )

    monkeypatch.setattr(
        ConversationsService,
        "get_participant_visibility",
        _fake_read_only_visibility,
    )

    service = MessagingService(session=db_session)
    with pytest.raises(MessageModificationForbiddenError):
        await service.delete_message(
            current_user_id=UUID(alice["user"]["id"]),
            raw_conversation_id=conv_id,
            raw_message_id=msg["id"],
        )


async def test_delete_message_auth_isolation_and_not_found(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Iso Del",
        username="alice_iso_del",
        email="alice_iso_del@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Iso Del",
        username="bob_iso_del",
        email="bob_iso_del@example.com",
    )
    charlie = await _register_user(
        client,
        fake_email_sender,
        display_name="Charlie Iso Del",
        username="charlie_iso_del",
        email="charlie_iso_del@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    msg = await _send_message(client, alice, conv_id, "Secret message")

    unauth = await client.delete(f"/api/v1/conversations/{conv_id}/messages/{msg['id']}")
    assert unauth.status_code == 401

    outsider = await client.delete(
        f"/api/v1/conversations/{conv_id}/messages/{msg['id']}",
        headers=_auth_headers(charlie),
    )
    assert outsider.status_code == 404
    assert outsider.json()["error"]["code"] == "conversation_unavailable"

    bad_mid = await client.delete(
        f"/api/v1/conversations/{conv_id}/messages/not-a-uuid",
        headers=_auth_headers(alice),
    )
    assert bad_mid.status_code == 404
    assert bad_mid.json()["error"]["code"] == "message_not_found"

    missing = await client.delete(
        f"/api/v1/conversations/{conv_id}/messages/{uuid4()}",
        headers=_auth_headers(alice),
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "message_not_found"


async def test_delete_message_rate_limit_returns_429_with_retry_after(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice RL Del",
        username="alice_rl_del",
        email="alice_rl_del@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob RL Del",
        username="bob_rl_del",
        email="bob_rl_del@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)

    msg = await _send_message(client, alice, conv_id, "Delete RL target")
    for i in range(MESSAGE_DELETE_USER_RULE.max_attempts):
        resp = await client.delete(
            f"/api/v1/conversations/{conv_id}/messages/{msg['id']}",
            headers=_auth_headers(alice),
        )
        expected_status = 200 if i == 0 else 409
        assert resp.status_code == expected_status, resp.text

    throttled = await client.delete(
        f"/api/v1/conversations/{conv_id}/messages/{msg['id']}",
        headers=_auth_headers(alice),
    )
    assert throttled.status_code == 429, throttled.text
    assert throttled.json()["error"]["code"] == "rate_limited"
    assert int(throttled.headers["retry-after"]) >= 1


# ---------------------------------------------------------------------------
# US-33 (Phase 5): Quoted replies (POST/GET .../messages & WS)
# ---------------------------------------------------------------------------


async def test_quoted_reply_send_live_display_name_edit_and_delete_updates(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Original",
        username="alice_qt1",
        email="alice_qt1@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Replier",
        username="bob_qt1",
        email="bob_qt1@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    orig = await _send_message(client, alice, conv_id, "Meet at 4 near the station")

    reply_resp = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "On my way!", "quoted_message_id": orig["id"]},
        headers=_auth_headers(bob),
    )
    assert reply_resp.status_code == 201, reply_resp.text
    reply = reply_resp.json()
    assert reply["quoted_message"] == {
        "id": orig["id"],
        "seq": orig["seq"],
        "sender_id": alice["user"]["id"],
        "sender_display_name": "Alice Original",
        "body_snippet": "Meet at 4 near the station",
        "is_deleted": False,
        "is_visible_to_viewer": True,
    }

    # Rename Alice (US-04) -> quoted_message.sender_display_name reflects live name.
    rename_resp = await client.patch(
        "/api/v1/users/me",
        json={"display_name": "Alice Renamed"},
        headers=_auth_headers(alice),
    )
    assert rename_resp.status_code == 200, rename_resp.text

    page_after_rename = await client.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth_headers(bob),
    )
    assert page_after_rename.status_code == 200
    items = page_after_rename.json()["items"]
    assert items[1]["quoted_message"]["sender_display_name"] == "Alice Renamed"
    assert items[1]["quoted_message"]["body_snippet"] == "Meet at 4 near the station"

    # Edit original -> GET .../messages returns updated body_snippet.
    edit_resp = await client.patch(
        f"/api/v1/conversations/{conv_id}/messages/{orig['id']}",
        json={"body": "Meet at 5 instead"},
        headers=_auth_headers(alice),
    )
    assert edit_resp.status_code == 200, edit_resp.text

    page_after_edit = await client.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth_headers(bob),
    )
    assert page_after_edit.status_code == 200
    assert page_after_edit.json()["items"][1]["quoted_message"] == {
        "id": orig["id"],
        "seq": orig["seq"],
        "sender_id": alice["user"]["id"],
        "sender_display_name": "Alice Renamed",
        "body_snippet": "Meet at 5 instead",
        "is_deleted": False,
        "is_visible_to_viewer": True,
    }

    # Delete original -> GET .../messages returns is_deleted=True, body_snippet=None.
    del_resp = await client.delete(
        f"/api/v1/conversations/{conv_id}/messages/{orig['id']}",
        headers=_auth_headers(alice),
    )
    assert del_resp.status_code == 200, del_resp.text

    page_after_delete = await client.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth_headers(bob),
    )
    assert page_after_delete.status_code == 200
    assert page_after_delete.json()["items"][1]["quoted_message"] == {
        "id": orig["id"],
        "seq": orig["seq"],
        "sender_id": alice["user"]["id"],
        "sender_display_name": "Alice Renamed",
        "body_snippet": None,
        "is_deleted": True,
        "is_visible_to_viewer": True,
    }


def test_quoted_reply_ws_events_include_quoted_message_and_affected_reply_ids(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = ws_env
    alice = _sync_register(
        tc,
        display_name="Alice QWS",
        username="alice_qws",
        email="alice_qws@example.com",
    )
    bob = _sync_register(
        tc,
        display_name="Bob QWS",
        username="bob_qws",
        email="bob_qws@example.com",
    )
    dm_resp = tc.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": bob["user"]["id"]},
        headers=_auth_headers(alice),
    )
    assert dm_resp.status_code in {200, 201}
    conv_id = str(dm_resp.json()["conversation"]["id"])

    orig_resp = tc.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "Original WS quote"},
        headers=_auth_headers(alice),
    )
    assert orig_resp.status_code == 201
    orig = orig_resp.json()

    t_a = _issue_ticket(tc, alice["access_token"])
    t_b = _issue_ticket(tc, bob["access_token"])

    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={t_a}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_a,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={t_b}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_b,
    ):
        assert ws_a.receive_json()["type"] == "connected"
        assert ws_b.receive_json()["type"] == "connected"

        reply_resp = tc.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"body": "Quoted reply via WS", "quoted_message_id": orig["id"]},
            headers=_auth_headers(bob),
        )
        assert reply_resp.status_code == 201, reply_resp.text
        reply = reply_resp.json()

        for ws in (ws_a, ws_b):
            evt = _receive_event(ws)
            assert evt["type"] == "message_created"
            assert evt["payload"]["message"]["quoted_message"] == {
                "id": orig["id"],
                "seq": orig["seq"],
                "sender_id": alice["user"]["id"],
                "sender_display_name": "Alice QWS",
                "body_snippet": "Original WS quote",
                "is_deleted": False,
                "is_visible_to_viewer": True,
            }

        edit_resp = tc.patch(
            f"/api/v1/conversations/{conv_id}/messages/{orig['id']}",
            json={"body": "Edited WS quote"},
            headers=_auth_headers(alice),
        )
        assert edit_resp.status_code == 200
        for ws in (ws_a, ws_b):
            evt = _receive_event(ws)
            assert evt["type"] == "message_edited"
            assert evt["payload"]["affected_reply_ids"] == [reply["id"]]

        del_resp = tc.delete(
            f"/api/v1/conversations/{conv_id}/messages/{orig['id']}",
            headers=_auth_headers(alice),
        )
        assert del_resp.status_code == 200
        for ws in (ws_a, ws_b):
            evt = _receive_event(ws)
            assert evt["type"] == "message_deleted"
            assert evt["payload"]["affected_reply_ids"] == [reply["id"]]


async def test_quoted_reply_rejects_deleted_cross_conv_missing_and_cleared_targets(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Rej",
        username="alice_qrej",
        email="alice_qrej@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Rej",
        username="bob_qrej",
        email="bob_qrej@example.com",
    )
    charlie = await _register_user(
        client,
        fake_email_sender,
        display_name="Charlie Rej",
        username="charlie_qrej",
        email="charlie_qrej@example.com",
    )
    conv_ab = await _open_dm(client, alice, bob)
    conv_ac = await _open_dm(client, alice, charlie)

    deleted_msg = await _send_message(client, alice, conv_ab, "Soon deleted")
    del_resp = await client.delete(
        f"/api/v1/conversations/{conv_ab}/messages/{deleted_msg['id']}",
        headers=_auth_headers(alice),
    )
    assert del_resp.status_code == 200

    other_conv_msg = await _send_message(client, alice, conv_ac, "Different DM")
    pre_clear_msg = await _send_message(client, alice, conv_ab, "Before Bob clears")

    # Bob clears DM history -> cannot quote pre-clear message.
    clear_resp = await client.post(
        f"/api/v1/conversations/{conv_ab}/clear",
        headers=_auth_headers(bob),
    )
    assert clear_resp.status_code == 200, clear_resp.text

    for target_id in (deleted_msg["id"], other_conv_msg["id"], str(uuid4()), pre_clear_msg["id"]):
        resp = await client.post(
            f"/api/v1/conversations/{conv_ab}/messages",
            json={"body": "Should fail", "quoted_message_id": target_id},
            headers=_auth_headers(bob),
        )
        assert resp.status_code == 400, f"target={target_id} resp={resp.status_code} {resp.text}"
        err = resp.json()["error"]
        assert err["code"] == "invalid_quoted_message"
        assert err["message"] == "The quoted message is no longer available."


async def test_quoted_reply_cleared_original_is_hidden_for_clearing_viewer_only(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Clr",
        username="alice_qclr",
        email="alice_qclr@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Clr",
        username="bob_qclr",
        email="bob_qclr@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    orig = await _send_message(client, alice, conv_id, "Secret pre-clear text")

    # Alice clears BEFORE Bob replies quoting orig.
    clear_resp = await client.post(
        f"/api/v1/conversations/{conv_id}/clear",
        headers=_auth_headers(alice),
    )
    assert clear_resp.status_code == 200, clear_resp.text

    # Bob has NOT cleared, so Bob can still quote orig.
    reply_resp = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "Replying after Alice cleared", "quoted_message_id": orig["id"]},
        headers=_auth_headers(bob),
    )
    assert reply_resp.status_code == 201, reply_resp.text

    # Alice sees reply with is_visible_to_viewer=False and body_snippet=None (0 leakage).
    alice_page = await client.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth_headers(alice),
    )
    assert alice_page.status_code == 200
    alice_items = alice_page.json()["items"]
    assert len(alice_items) == 1
    assert alice_items[0]["quoted_message"] == {
        "id": orig["id"],
        "seq": orig["seq"],
        "sender_id": None,
        "sender_display_name": None,
        "body_snippet": None,
        "is_deleted": None,
        "is_visible_to_viewer": False,
    }

    # Bob still sees full visible quote snippet.
    bob_page = await client.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth_headers(bob),
    )
    assert bob_page.status_code == 200
    bob_reply = bob_page.json()["items"][1]
    assert bob_reply["quoted_message"]["is_visible_to_viewer"] is True
    assert bob_reply["quoted_message"]["body_snippet"] == "Secret pre-clear text"


async def test_quoted_reply_in_blocked_dm_is_isolated_to_blocked_sender(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice BlkQ",
        username="alice_qblk",
        email="alice_qblk@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob BlkQ",
        username="bob_qblk",
        email="bob_qblk@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    pre_block = await _send_message(client, alice, conv_id, "Before block")

    blk_resp = await client.put(
        f"/api/v1/blocks/{bob['user']['id']}",
        headers=_auth_headers(alice),
    )
    assert blk_resp.status_code == 200, blk_resp.text

    # Blocked user Bob sends a quoted reply referencing pre_block -> succeeds discreetly.
    reply_resp = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "Isolated quoted reply", "quoted_message_id": pre_block["id"]},
        headers=_auth_headers(bob),
    )
    assert reply_resp.status_code == 201, reply_resp.text
    reply = reply_resp.json()
    assert reply["quoted_message"]["id"] == pre_block["id"]
    assert reply["quoted_message"]["body_snippet"] == "Before block"

    row = (
        await db_session.execute(
            select(MessageModel.visible_only_to_user_id).where(MessageModel.id == UUID(reply["id"]))
        )
    ).scalar_one()
    assert row == UUID(bob["user"]["id"])

    # Alice never sees Bob's isolated quoted reply during the block...
    alice_during = await client.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth_headers(alice),
    )
    assert [m["id"] for m in alice_during.json()["items"]] == [pre_block["id"]]

    # ...or after unblocking.
    unblk_resp = await client.delete(
        f"/api/v1/blocks/{bob['user']['id']}",
        headers=_auth_headers(alice),
    )
    assert unblk_resp.status_code == 200, unblk_resp.text

    alice_after = await client.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth_headers(alice),
    )
    assert [m["id"] for m in alice_after.json()["items"]] == [pre_block["id"]]


# ---------------------------------------------------------------------------
# US-34 (Phase 6): GET /api/v1/conversations/{conversation_id}/messages/search
# ---------------------------------------------------------------------------


async def test_search_messages_literal_case_insensitive_and_newest_first(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Search",
        username="alice_srch1",
        email="alice_srch1@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Search",
        username="bob_srch1",
        email="bob_srch1@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)

    m1 = await _send_message(client, alice, conv_id, "First DEADLINE reminder")
    await _send_message(client, bob, conv_id, "Completely unrelated note")
    m2 = await _send_message(client, bob, conv_id, "Moving the deadline to Friday")
    m3 = await _send_message(client, alice, conv_id, "Deadline confirmed for 5pm")
    m_special = await _send_message(client, alice, conv_id, r"Price is 100%_off \*.+?[(^$]")

    resp = await client.get(
        f"/api/v1/conversations/{conv_id}/messages/search",
        params={"q": "  deadline  "},
        headers=_auth_headers(alice),
    )
    assert resp.status_code == 200, resp.text
    assert resp.headers.get("cache-control") == "no-store"
    data = resp.json()
    assert data["query"] == "deadline"
    assert data["total_matches"] == 3
    assert data["truncated"] is False
    assert [match["id"] for match in data["matches"]] == [m3["id"], m2["id"], m1["id"]]
    assert [match["seq"] for match in data["matches"]] == [m3["seq"], m2["seq"], m1["seq"]]

    # Special SQL LIKE and regex characters match strictly as literals.
    for literal in ("%", "_", "\\", "*", ".", "+", "?", "[", "(", "^", "$"):
        lit_resp = await client.get(
            f"/api/v1/conversations/{conv_id}/messages/search",
            params={"q": literal},
            headers=_auth_headers(bob),
        )
        assert lit_resp.status_code == 200, lit_resp.text
        lit_data = lit_resp.json()
        assert [m["id"] for m in lit_data["matches"]] == [m_special["id"]], (
            f"Expected exact literal match for {literal!r}, got {lit_data}"
        )


async def test_search_messages_empty_whitespace_and_max_length_validation(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice ValS",
        username="alice_srch_val",
        email="alice_srch_val@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob ValS",
        username="bob_srch_val",
        email="bob_srch_val@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    await _send_message(client, alice, conv_id, "Some searchable content")

    for empty_q in ("", "   ", "\t\n"):
        resp = await client.get(
            f"/api/v1/conversations/{conv_id}/messages/search",
            params={"q": empty_q},
            headers=_auth_headers(alice),
        )
        assert resp.status_code == 200, resp.text
        assert resp.json() == {
            "query": "",
            "total_matches": 0,
            "matches": [],
            "truncated": False,
        }

    too_long = await client.get(
        f"/api/v1/conversations/{conv_id}/messages/search",
        params={"q": "x" * 201},
        headers=_auth_headers(alice),
    )
    assert too_long.status_code == 422, too_long.text


async def test_search_messages_excludes_deleted_and_placeholder_text(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice DelS",
        username="alice_srch_del",
        email="alice_srch_del@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob DelS",
        username="bob_srch_del",
        email="bob_srch_del@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    to_delete = await _send_message(client, alice, conv_id, "Secret deleted keyword")
    kept = await _send_message(client, bob, conv_id, "Another keyword stays")

    del_resp = await client.delete(
        f"/api/v1/conversations/{conv_id}/messages/{to_delete['id']}",
        headers=_auth_headers(alice),
    )
    assert del_resp.status_code == 200, del_resp.text

    kw_resp = await client.get(
        f"/api/v1/conversations/{conv_id}/messages/search",
        params={"q": "keyword"},
        headers=_auth_headers(alice),
    )
    assert kw_resp.status_code == 200
    assert [m["id"] for m in kw_resp.json()["matches"]] == [kept["id"]]

    placeholder_resp = await client.get(
        f"/api/v1/conversations/{conv_id}/messages/search",
        params={"q": DELETED_MESSAGE_PLACEHOLDER},
        headers=_auth_headers(bob),
    )
    assert placeholder_resp.status_code == 200
    assert placeholder_resp.json()["total_matches"] == 0
    assert placeholder_resp.json()["matches"] == []

    deleted_word_resp = await client.get(
        f"/api/v1/conversations/{conv_id}/messages/search",
        params={"q": "deleted"},
        headers=_auth_headers(bob),
    )
    assert deleted_word_resp.status_code == 200
    assert deleted_word_resp.json()["total_matches"] == 0


async def test_search_messages_excludes_cleared_dm_history_only_for_clearing_user(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice ClrS",
        username="alice_srch_clr",
        email="alice_srch_clr@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob ClrS",
        username="bob_srch_clr",
        email="bob_srch_clr@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    before_clear = await _send_message(client, alice, conv_id, "Alpha milestone report")

    clr_resp = await client.post(
        f"/api/v1/conversations/{conv_id}/clear",
        headers=_auth_headers(alice),
    )
    assert clr_resp.status_code == 200, clr_resp.text

    after_clear = await _send_message(client, bob, conv_id, "Beta milestone update")

    alice_resp = await client.get(
        f"/api/v1/conversations/{conv_id}/messages/search",
        params={"q": "milestone"},
        headers=_auth_headers(alice),
    )
    assert alice_resp.status_code == 200
    assert [m["id"] for m in alice_resp.json()["matches"]] == [after_clear["id"]]

    bob_resp = await client.get(
        f"/api/v1/conversations/{conv_id}/messages/search",
        params={"q": "milestone"},
        headers=_auth_headers(bob),
    )
    assert bob_resp.status_code == 200
    assert [m["id"] for m in bob_resp.json()["matches"]] == [
        after_clear["id"],
        before_clear["id"],
    ]


async def test_search_messages_excludes_blocked_isolated_and_other_conversations(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice IsoS",
        username="alice_srch_iso",
        email="alice_srch_iso@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob IsoS",
        username="bob_srch_iso",
        email="bob_srch_iso@example.com",
    )
    charlie = await _register_user(
        client,
        fake_email_sender,
        display_name="Charlie IsoS",
        username="charlie_srch_iso",
        email="charlie_srch_iso@example.com",
    )
    conv_ab = await _open_dm(client, alice, bob)
    conv_ac = await _open_dm(client, alice, charlie)

    shared = await _send_message(client, alice, conv_ab, "Phoenix launch plan")
    await _send_message(client, charlie, conv_ac, "Phoenix secret in other chat")

    blk_resp = await client.put(
        f"/api/v1/blocks/{bob['user']['id']}",
        headers=_auth_headers(alice),
    )
    assert blk_resp.status_code == 200, blk_resp.text

    bob_isolated = await _send_message(client, bob, conv_ab, "Phoenix isolated note")

    # Alice sees only the shared pre-block message in conv_ab (not Bob's isolated, not conv_ac).
    alice_resp = await client.get(
        f"/api/v1/conversations/{conv_ab}/messages/search",
        params={"q": "phoenix"},
        headers=_auth_headers(alice),
    )
    assert alice_resp.status_code == 200
    assert [m["id"] for m in alice_resp.json()["matches"]] == [shared["id"]]

    # Bob sees both his isolated note and the shared pre-block message.
    bob_resp = await client.get(
        f"/api/v1/conversations/{conv_ab}/messages/search",
        params={"q": "phoenix"},
        headers=_auth_headers(bob),
    )
    assert bob_resp.status_code == 200
    assert [m["id"] for m in bob_resp.json()["matches"]] == [
        bob_isolated["id"],
        shared["id"],
    ]

    # Global sidebar search MUST NOT match message bodies.
    sidebar_resp = await client.get(
        "/api/v1/search",
        params={"q": "phoenix"},
        headers=_auth_headers(alice),
    )
    assert sidebar_resp.status_code == 200
    sidebar_data = sidebar_resp.json()
    assert sidebar_data["conversations"] == []
    assert sidebar_data["users"] == []


async def test_search_messages_auth_non_participant_and_rate_limit(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice RL S",
        username="alice_srch_rl",
        email="alice_srch_rl@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob RL S",
        username="bob_srch_rl",
        email="bob_srch_rl@example.com",
    )
    charlie = await _register_user(
        client,
        fake_email_sender,
        display_name="Charlie RL S",
        username="charlie_srch_rl",
        email="charlie_srch_rl@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    await _send_message(client, alice, conv_id, "Throttle test body")

    unauth = await client.get(
        f"/api/v1/conversations/{conv_id}/messages/search",
        params={"q": "throttle"},
    )
    assert unauth.status_code == 401

    outsider = await client.get(
        f"/api/v1/conversations/{conv_id}/messages/search",
        params={"q": "throttle"},
        headers=_auth_headers(charlie),
    )
    assert outsider.status_code == 404
    assert outsider.json()["error"]["code"] == "conversation_unavailable"

    for _ in range(MESSAGE_SEARCH_USER_RULE.max_attempts):
        resp = await client.get(
            f"/api/v1/conversations/{conv_id}/messages/search",
            params={"q": "throttle"},
            headers=_auth_headers(alice),
        )
        assert resp.status_code == 200, resp.text

    throttled = await client.get(
        f"/api/v1/conversations/{conv_id}/messages/search",
        params={"q": "throttle"},
        headers=_auth_headers(alice),
    )
    assert throttled.status_code == 429, throttled.text
    assert throttled.json()["error"]["code"] == "rate_limited"
    assert int(throttled.headers["retry-after"]) >= 1


def test_quoted_reply_post_unblock_ws_hides_isolated_original_from_blocker(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = ws_env
    alice = _sync_register(
        tc,
        display_name="Alice Unblock WS",
        username="alice_ub_ws",
        email="alice_ub_ws@example.com",
    )
    bob = _sync_register(
        tc,
        display_name="Bob Unblock WS",
        username="bob_ub_ws",
        email="bob_ub_ws@example.com",
    )
    dm_resp = tc.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": bob["user"]["id"]},
        headers=_auth_headers(alice),
    )
    assert dm_resp.status_code in {200, 201}
    conv_id = str(dm_resp.json()["conversation"]["id"])

    # Alice blocks Bob, Bob sends an isolated message only visible to Bob.
    blk = tc.put(
        f"/api/v1/blocks/{bob['user']['id']}",
        headers=_auth_headers(alice),
    )
    assert blk.status_code == 200, blk.text

    isolated_resp = tc.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "Secret isolated message during block"},
        headers=_auth_headers(bob),
    )
    assert isolated_resp.status_code == 201, isolated_resp.text
    isolated = isolated_resp.json()

    # Alice unblocks Bob so subsequent messages from Bob are broadcast to Alice too.
    unblk = tc.delete(
        f"/api/v1/blocks/{bob['user']['id']}",
        headers=_auth_headers(alice),
    )
    assert unblk.status_code == 200, unblk.text

    t_a = _issue_ticket(tc, alice["access_token"])
    t_b = _issue_ticket(tc, bob["access_token"])

    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={t_a}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_a,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={t_b}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_b,
    ):
        assert ws_a.receive_json()["type"] == "connected"
        assert ws_b.receive_json()["type"] == "connected"

        reply_resp = tc.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={
                "body": "Public follow-up quoting isolated",
                "quoted_message_id": isolated["id"],
            },
            headers=_auth_headers(bob),
        )
        assert reply_resp.status_code == 201, reply_resp.text

        # Bob (author of the isolated message) sees the quoted snippet.
        bob_evt = _receive_event(ws_b)
        assert bob_evt["type"] == "message_created"
        bob_quote = bob_evt["payload"]["message"]["quoted_message"]
        assert bob_quote["is_visible_to_viewer"] is True
        assert bob_quote["body_snippet"] == "Secret isolated message during block"

        # Alice (former blocker) receives the new message, but NOT the isolated quote snippet.
        alice_evt = _receive_event(ws_a)
        assert alice_evt["type"] == "message_created"
        alice_quote = alice_evt["payload"]["message"]["quoted_message"]
        assert alice_quote["is_visible_to_viewer"] is False
        assert alice_quote["body_snippet"] is None


def test_edit_and_delete_ws_exclude_viewer_whose_clear_cutoff_hides_message(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = ws_env
    alice = _sync_register(
        tc,
        display_name="Alice ClearWS",
        username="alice_clr_ws",
        email="alice_clr_ws@example.com",
    )
    bob = _sync_register(
        tc,
        display_name="Bob ClearWS",
        username="bob_clr_ws",
        email="bob_clr_ws@example.com",
    )
    dm_resp = tc.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": bob["user"]["id"]},
        headers=_auth_headers(alice),
    )
    assert dm_resp.status_code in {200, 201}
    conv_id = str(dm_resp.json()["conversation"]["id"])

    msg1_resp = tc.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "Before Bob clears"},
        headers=_auth_headers(alice),
    )
    assert msg1_resp.status_code == 201
    msg1 = msg1_resp.json()

    clear_resp = tc.post(
        f"/api/v1/conversations/{conv_id}/clear",
        headers=_auth_headers(bob),
    )
    assert clear_resp.status_code == 200, clear_resp.text

    msg2_resp = tc.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "After Bob clears"},
        headers=_auth_headers(alice),
    )
    assert msg2_resp.status_code == 201
    msg2 = msg2_resp.json()

    t_a = _issue_ticket(tc, alice["access_token"])
    t_b = _issue_ticket(tc, bob["access_token"])

    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={t_a}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_a,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={t_b}", headers={"origin": ALLOWED_ORIGIN}
        ) as ws_b,
    ):
        assert ws_a.receive_json()["type"] == "connected"
        assert ws_b.receive_json()["type"] == "connected"

        # Alice edits msg1 (hidden from Bob by clear cutoff).
        edit1 = tc.patch(
            f"/api/v1/conversations/{conv_id}/messages/{msg1['id']}",
            json={"body": "Before Bob clears (edited)"},
            headers=_auth_headers(alice),
        )
        assert edit1.status_code == 200, edit1.text
        alice_edit1 = _receive_event(ws_a)
        assert alice_edit1["type"] == "message_edited"
        assert alice_edit1["payload"]["message"]["id"] == msg1["id"]

        # Alice deletes msg1 (still hidden from Bob by clear cutoff).
        del1 = tc.delete(
            f"/api/v1/conversations/{conv_id}/messages/{msg1['id']}",
            headers=_auth_headers(alice),
        )
        assert del1.status_code == 200, del1.text
        alice_del1 = _receive_event(ws_a)
        assert alice_del1["type"] == "message_deleted"
        assert alice_del1["payload"]["message_id"] == msg1["id"]

        # Alice edits msg2 (visible to both Alice and Bob).
        edit2 = tc.patch(
            f"/api/v1/conversations/{conv_id}/messages/{msg2['id']}",
            json={"body": "After Bob clears (edited)"},
            headers=_auth_headers(alice),
        )
        assert edit2.status_code == 200, edit2.text
        alice_edit2 = _receive_event(ws_a)
        assert alice_edit2["type"] == "message_edited"
        assert alice_edit2["payload"]["message"]["id"] == msg2["id"]

        # Bob's very first event MUST be the edit of msg2, never msg1's edit/delete.
        bob_first = _receive_event(ws_b)
        assert bob_first["type"] == "message_edited"
        assert bob_first["payload"]["message"]["id"] == msg2["id"]


async def test_edit_message_reply_hydrates_viewer_scoped_quoted_message(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice EditQuote",
        username="alice_ed_q",
        email="alice_ed_q@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob EditQuote",
        username="bob_ed_q",
        email="bob_ed_q@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    orig = await _send_message(client, alice, conv_id, "Original to quote")

    reply_resp = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "Initial reply body", "quoted_message_id": orig["id"]},
        headers=_auth_headers(bob),
    )
    assert reply_resp.status_code == 201, reply_resp.text
    reply = reply_resp.json()

    # Changed edit hydrates quoted_message.
    edit_resp = await client.patch(
        f"/api/v1/conversations/{conv_id}/messages/{reply['id']}",
        json={"body": "Edited reply body"},
        headers=_auth_headers(bob),
    )
    assert edit_resp.status_code == 200, edit_resp.text
    edited = edit_resp.json()
    assert edited["quoted_message"] == {
        "id": orig["id"],
        "seq": orig["seq"],
        "sender_id": alice["user"]["id"],
        "sender_display_name": "Alice EditQuote",
        "body_snippet": "Original to quote",
        "is_deleted": False,
        "is_visible_to_viewer": True,
    }

    # No-op edit also hydrates quoted_message.
    noop_resp = await client.patch(
        f"/api/v1/conversations/{conv_id}/messages/{reply['id']}",
        json={"body": "  Edited reply body  "},
        headers=_auth_headers(bob),
    )
    assert noop_resp.status_code == 200, noop_resp.text
    assert noop_resp.json()["quoted_message"] == edited["quoted_message"]

    # After the original is deleted, editing the reply reflects is_deleted=True, body_snippet=None.
    del_resp = await client.delete(
        f"/api/v1/conversations/{conv_id}/messages/{orig['id']}",
        headers=_auth_headers(alice),
    )
    assert del_resp.status_code == 200, del_resp.text

    edit_after_del = await client.patch(
        f"/api/v1/conversations/{conv_id}/messages/{reply['id']}",
        json={"body": "Edited reply after original deleted"},
        headers=_auth_headers(bob),
    )
    assert edit_after_del.status_code == 200, edit_after_del.text
    assert edit_after_del.json()["quoted_message"] == {
        "id": orig["id"],
        "seq": orig["seq"],
        "sender_id": alice["user"]["id"],
        "sender_display_name": "Alice EditQuote",
        "body_snippet": None,
        "is_deleted": True,
        "is_visible_to_viewer": True,
    }


async def test_send_message_quote_locks_row_for_share_against_concurrent_delete(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    import asyncio

    from sqlalchemy import update

    from app.modules.blocking.infrastructure.repository import BlockingRepository
    from app.modules.messaging.domain.errors import InvalidQuotedMessageError
    from app.modules.messaging.infrastructure.models import MessageModel
    from app.modules.messaging.infrastructure.repository import MessagingRepository

    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice LockQ",
        username="alice_lockq",
        email="alice_lockq@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob LockQ",
        username="bob_lockq",
        email="bob_lockq@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    orig = await _send_message(client, alice, conv_id, "Message to delete concurrently")

    orig_uuid = UUID(orig["id"])
    conv_uuid = UUID(conv_id)
    bob_uuid = UUID(bob["user"]["id"])
    session_factory = app.state.session_factory

    # Session 1 locks the message FOR UPDATE and soft-deletes it before committing.
    async with session_factory() as s1:
        await s1.execute(
            update(MessageModel)
            .where(MessageModel.id == orig_uuid)
            .values(body="", edited_at=None, deleted_at=datetime.now(UTC))
        )
        await s1.flush()

        # Session 2 attempts to send a reply quoting the locked row; it must wait on FOR SHARE.
        async def attempt_quote() -> None:
            async with session_factory() as s2:
                repo2 = MessagingRepository(s2, blocking_queries=BlockingRepository(s2))
                await repo2.create_message_and_touch_conversation(
                    conversation_id=conv_uuid,
                    sender_id=bob_uuid,
                    sender_display_name="Bob LockQ",
                    body="Late reply",
                    created_at=datetime.now(UTC),
                    quoted_message_id=orig_uuid,
                )

        quote_task = asyncio.create_task(attempt_quote())
        # Wait deterministically until PostgreSQL reports Session 2 blocked on the row lock.
        async with session_factory() as obs:
            lock_observed = False
            for _ in range(500):
                res = await obs.execute(
                    text(
                        "SELECT count(*) FROM pg_stat_activity "
                        "WHERE datname = current_database() AND wait_event_type = 'Lock'"
                    )
                )
                if int(res.scalar_one()) > 0:
                    lock_observed = True
                    break
                await asyncio.sleep(0)
            assert lock_observed, "send_message must wait for FOR UPDATE lock on quoted row"
        assert not quote_task.done(), "send_message must wait for FOR UPDATE lock on quoted row"

        await s1.commit()

    with pytest.raises(InvalidQuotedMessageError):
        await quote_task
