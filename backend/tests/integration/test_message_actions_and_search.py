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
            evt = ws.receive_json()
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
            assert ws.receive_json()["type"] == "message_created"

        # Edit older message -> WS event has updated_preview == None.
        older_edit = tc.patch(
            f"/api/v1/conversations/{conv_id}/messages/{msg1['id']}",
            json={"body": "Edited older"},
            headers=_auth_headers(alice),
        )
        assert older_edit.status_code == 200
        for ws in (ws_a1, ws_a2, ws_b):
            evt = ws.receive_json()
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
            evt = ws.receive_json()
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
            evt = ws.receive_json()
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
