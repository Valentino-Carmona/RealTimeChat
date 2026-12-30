from __future__ import annotations

from collections.abc import Generator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.websockets import WebSocketDisconnect

from app.core.config import Settings
from app.core.rate_limit import WS_TICKET_USER_RULE, InMemoryRateLimiter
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


async def _truncate_db(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.execute(text(TRUNCATE_SQL))


def _call_portal(tc: TestClient, func: Any, *args: Any) -> Any:
    assert tc.portal is not None
    return tc.portal.call(func, *args)


def _register_user(
    tc: TestClient,
    *,
    display_name: str,
    username: str,
    email: str,
    password: str = "StrongPass123!",
) -> dict[str, Any]:
    response = tc.post(
        "/api/v1/auth/register",
        json={
            "display_name": display_name,
            "username": username,
            "email": email,
            "password": password,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def _auth_headers(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"}


def _issue_ticket(tc: TestClient, access_token: str) -> str:
    response = tc.post("/api/v1/auth/ws-ticket", headers=_auth_headers(access_token))
    assert response.status_code == 200, response.text
    assert response.headers.get("cache-control") == "no-store"
    assert response.headers.get("pragma") == "no-cache"
    data = response.json()
    assert data["expires_in"] == 30
    assert isinstance(data["ticket"], str)
    assert len(data["ticket"]) >= 32
    return str(data["ticket"])


def test_ws_ticket_requires_auth_and_sets_no_store(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = ws_env
    response = tc.post("/api/v1/auth/ws-ticket")
    assert response.status_code == 401
    assert response.headers.get("cache-control") == "no-store"
    assert response.headers.get("pragma") == "no-cache"


def test_ws_ticket_enforces_rate_limit(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = ws_env
    alice = _register_user(
        tc,
        display_name="Alice",
        username="alice_ws",
        email="alice_ws@example.com",
    )
    for _ in range(WS_TICKET_USER_RULE.max_attempts):
        resp = tc.post(
            "/api/v1/auth/ws-ticket",
            headers=_auth_headers(alice["access_token"]),
        )
        assert resp.status_code == 200

    limited = tc.post(
        "/api/v1/auth/ws-ticket",
        headers=_auth_headers(alice["access_token"]),
    )
    assert limited.status_code == 429
    assert int(limited.headers["retry-after"]) >= 1
    assert limited.json()["error"]["code"] == "rate_limited"


def test_ws_handshake_emits_connected_handles_ping_and_releases_db_connection(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    application, tc, _ = ws_env
    alice = _register_user(
        tc,
        display_name="Alice",
        username="alice_conn",
        email="alice_conn@example.com",
    )
    ticket = _issue_ticket(tc, alice["access_token"])

    with tc.websocket_connect(
        f"/api/v1/ws?ticket={ticket}",
        headers={"origin": ALLOWED_ORIGIN},
    ) as ws:
        connected = ws.receive_json()
        assert connected["v"] == 1
        assert connected["type"] == "connected"
        assert isinstance(connected["event_id"], str)
        assert isinstance(connected["occurred_at"], str)
        assert isinstance(connected["payload"]["server_time"], str)

        # DB connection must be released immediately after handshake.
        pool = application.state.db_engine.pool
        if hasattr(pool, "checkedout"):
            assert pool.checkedout() == 0

        ws.send_json({"v": 1, "type": "ping"})
        pong = ws.receive_json()
        assert pong["v"] == 1
        assert pong["type"] == "pong"
        assert pong["payload"] == {}


def test_ws_rejects_missing_unknown_expired_and_reused_tickets(
    test_settings: Settings,
) -> None:
    # Use a 0-second TTL store to verify expiration deterministically without sleeping.
    expired_store = InMemoryWsTicketStore(ttl_seconds=0.0)
    application = create_app(
        test_settings,
        email_sender=FakeEmailSender(),
        rate_limiter=InMemoryRateLimiter(),
        ws_ticket_store=expired_store,
    )
    with TestClient(application) as tc:
        _call_portal(tc, _truncate_db, application.state.db_engine)
        alice = _register_user(
            tc,
            display_name="Alice",
            username="alice_exp",
            email="alice_exp@example.com",
        )
        expired_ticket = _issue_ticket(tc, alice["access_token"])
        with (
            pytest.raises(WebSocketDisconnect) as exc_expired,
            tc.websocket_connect(
                f"/api/v1/ws?ticket={expired_ticket}",
                headers={"origin": ALLOWED_ORIGIN},
            ),
        ):
            pass
        assert exc_expired.value.code == 4401
        _call_portal(tc, _truncate_db, application.state.db_engine)

    # Verify missing, unknown, and reused tickets on a normal TTL store.
    normal_app = create_app(
        test_settings,
        email_sender=FakeEmailSender(),
        rate_limiter=InMemoryRateLimiter(),
        ws_ticket_store=InMemoryWsTicketStore(),
    )
    with TestClient(normal_app) as tc:
        _call_portal(tc, _truncate_db, normal_app.state.db_engine)
        alice = _register_user(
            tc,
            display_name="Alice",
            username="alice_reuse",
            email="alice_reuse@example.com",
        )
        for bad_path in ("/api/v1/ws", "/api/v1/ws?ticket=not-a-real-ticket"):
            with (
                pytest.raises(WebSocketDisconnect) as exc_bad,
                tc.websocket_connect(bad_path, headers={"origin": ALLOWED_ORIGIN}),
            ):
                pass
            assert exc_bad.value.code == 4401

        ticket = _issue_ticket(tc, alice["access_token"])
        with tc.websocket_connect(
            f"/api/v1/ws?ticket={ticket}",
            headers={"origin": ALLOWED_ORIGIN},
        ) as ws:
            assert ws.receive_json()["type"] == "connected"

        with (
            pytest.raises(WebSocketDisconnect) as exc_reused,
            tc.websocket_connect(
                f"/api/v1/ws?ticket={ticket}",
                headers={"origin": ALLOWED_ORIGIN},
            ),
        ):
            pass
        assert exc_reused.value.code == 4401
        _call_portal(tc, _truncate_db, normal_app.state.db_engine)


def test_ws_rejects_disallowed_origin_and_missing_origin_in_production(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = ws_env
    alice = _register_user(
        tc,
        display_name="Alice",
        username="alice_orig",
        email="alice_orig@example.com",
    )
    ticket = _issue_ticket(tc, alice["access_token"])

    with (
        pytest.raises(WebSocketDisconnect) as exc_origin,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={ticket}",
            headers={"origin": "https://evil.example.com"},
        ),
    ):
        pass
    assert exc_origin.value.code == 4403

    prod_settings = Settings(
        _env_file=None,
        APP_ENV="production",
        DATABASE_URL="postgresql+asyncpg://prod_user:strong-secret@db.internal:5432/app",
        JWT_SECRET_KEY="p" * 32,
        CORS_ALLOWED_ORIGINS="https://chat.example.com",
        FRONTEND_BASE_URL="https://chat.example.com",
        EMAIL_PROVIDER="brevo",
        BREVO_API_KEY="xkeysib-dummy",
        EMAIL_FROM_ADDRESS="no-reply@example.com",
    )
    prod_app = create_app(prod_settings)
    with TestClient(prod_app) as prod_tc:
        with (
            pytest.raises(WebSocketDisconnect) as exc_missing,
            prod_tc.websocket_connect("/api/v1/ws?ticket=any"),
        ):
            pass
        assert exc_missing.value.code == 4403


def test_ws_rejects_session_revoked_between_ticket_and_upgrade(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    _, tc, _ = ws_env
    alice = _register_user(
        tc,
        display_name="Alice",
        username="alice_rev",
        email="alice_rev@example.com",
    )
    ticket = _issue_ticket(tc, alice["access_token"])

    logout_resp = tc.post(
        "/api/v1/auth/logout",
        headers=_auth_headers(alice["access_token"]),
    )
    assert logout_resp.status_code == 204

    with (
        pytest.raises(WebSocketDisconnect) as exc_revoked,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={ticket}",
            headers={"origin": ALLOWED_ORIGIN},
        ),
    ):
        pass
    assert exc_revoked.value.code == 4401


async def _backdate_last_rotated_at(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE device_sessions "
                "SET created_at = now() - interval '120 seconds', "
                "    last_rotated_at = now() - interval '60 seconds' "
                "WHERE last_rotated_at IS NOT NULL"
            )
        )


def _extract_reset_token(tc: TestClient) -> str:
    import re

    outbox = tc.get("/api/v1/__test__/outbox").json()
    for message in reversed(outbox):
        body = f"{message.get('text_content', '')} {message.get('html_content', '')}"
        match = re.search(r"token=([A-Za-z0-9\-_]+)", body)
        if match:
            return match.group(1)
    raise AssertionError("No password recovery token found in test outbox")


def test_logout_immediately_closes_active_websocket_with_4401(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    application, tc, _ = ws_env
    alice = _register_user(
        tc,
        display_name="Alice",
        username="alice_logout",
        email="alice_logout@example.com",
    )
    ticket = _issue_ticket(tc, alice["access_token"])

    with tc.websocket_connect(
        f"/api/v1/ws?ticket={ticket}",
        headers={"origin": ALLOWED_ORIGIN},
    ) as ws:
        assert ws.receive_json()["type"] == "connected"
        logout_resp = tc.post(
            "/api/v1/auth/logout",
            headers=_auth_headers(alice["access_token"]),
        )
        assert logout_resp.status_code == 204
        assert application.state.realtime_broker.active_connection_count() == 0

        with pytest.raises(WebSocketDisconnect) as exc_close:
            ws.receive_json()
        assert exc_close.value.code == 4401

    assert application.state.realtime_broker.active_connection_count() == 0


def test_refresh_reuse_closes_socket_and_success_updates_expiry(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    application, tc, _ = ws_env
    alice = _register_user(
        tc,
        display_name="Alice",
        username="alice_refresh",
        email="alice_refresh@example.com",
    )
    initial_refresh = alice["refresh_token"]
    ticket = _issue_ticket(tc, alice["access_token"])

    with tc.websocket_connect(
        f"/api/v1/ws?ticket={ticket}",
        headers={"origin": ALLOWED_ORIGIN},
    ) as ws:
        assert ws.receive_json()["type"] == "connected"
        broker = application.state.realtime_broker
        conn_id = next(iter(broker._by_id))
        old_expiry = broker._by_id[conn_id].session_expires_at

        rotated = tc.post("/api/v1/auth/refresh", json={"refresh_token": initial_refresh})
        assert rotated.status_code == 200
        new_expiry = broker._by_id[conn_id].session_expires_at
        assert new_expiry > old_expiry

        _call_portal(tc, _backdate_last_rotated_at, application.state.db_engine)
        reuse = tc.post("/api/v1/auth/refresh", json={"refresh_token": initial_refresh})
        assert reuse.status_code == 401
        assert broker.active_connection_count() == 0

        with pytest.raises(WebSocketDisconnect) as exc_close:
            ws.receive_json()
        assert exc_close.value.code == 4401

    assert application.state.realtime_broker.active_connection_count() == 0


def test_password_recovery_confirm_closes_all_user_websockets(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    application, tc, _ = ws_env
    alice = _register_user(
        tc,
        display_name="Alice",
        username="alice_pwreset",
        email="alice_pwreset@example.com",
    )
    ticket = _issue_ticket(tc, alice["access_token"])

    with tc.websocket_connect(
        f"/api/v1/ws?ticket={ticket}",
        headers={"origin": ALLOWED_ORIGIN},
    ) as ws:
        assert ws.receive_json()["type"] == "connected"

        req_resp = tc.post(
            "/api/v1/auth/password-recovery/request",
            json={"email": "alice_pwreset@example.com"},
        )
        assert req_resp.status_code == 202
        reset_token = _extract_reset_token(tc)

        confirm_resp = tc.post(
            "/api/v1/auth/password-recovery/confirm",
            json={
                "token": reset_token,
                "new_password": "NewStrongPassword456!",
                "confirm_password": "NewStrongPassword456!",
            },
        )
        assert confirm_resp.status_code == 200
        assert application.state.realtime_broker.active_connection_count() == 0

        with pytest.raises(WebSocketDisconnect) as exc_close:
            ws.receive_json()
        assert exc_close.value.code == 4401

    assert application.state.realtime_broker.active_connection_count() == 0


def test_send_message_publishes_targeted_message_created_to_all_participant_tabs(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
    caplog: pytest.LogCaptureFixture,
) -> None:
    _, tc, _ = ws_env
    alice = _register_user(
        tc,
        display_name="Alice Vance",
        username="alice_msg",
        email="alice_msg@example.com",
    )
    bob = _register_user(
        tc,
        display_name="Bob Martin",
        username="bob_msg",
        email="bob_msg@example.com",
    )
    charlie = _register_user(
        tc,
        display_name="Charlie Outsider",
        username="charlie_msg",
        email="charlie_msg@example.com",
    )

    dm_resp = tc.post(
        "/api/v1/conversations/dm",
        headers=_auth_headers(alice["access_token"]),
        json={"recipient_id": bob["user"]["id"]},
    )
    assert dm_resp.status_code in (200, 201), dm_resp.text
    conv_id = dm_resp.json()["conversation"]["id"]

    # Confirm 0-message DM is initially hidden from Bob (003 INV-3).
    bob_list_before = tc.get(
        "/api/v1/conversations",
        headers=_auth_headers(bob["access_token"]),
    )
    assert bob_list_before.status_code == 200
    assert bob_list_before.json()["items"] == []

    alice_ticket = _issue_ticket(tc, alice["access_token"])
    bob_ticket_1 = _issue_ticket(tc, bob["access_token"])
    bob_ticket_2 = _issue_ticket(tc, bob["access_token"])
    charlie_ticket = _issue_ticket(tc, charlie["access_token"])
    secret_body = "super-confidential-message-body-9f8e7d"

    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_ticket}",
            headers={"origin": ALLOWED_ORIGIN},
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_ticket_1}",
            headers={"origin": ALLOWED_ORIGIN},
        ) as ws_bob_1,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_ticket_2}",
            headers={"origin": ALLOWED_ORIGIN},
        ) as ws_bob_2,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={charlie_ticket}",
            headers={"origin": ALLOWED_ORIGIN},
        ) as ws_charlie,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob_1.receive_json()["type"] == "connected"
        assert ws_bob_2.receive_json()["type"] == "connected"
        assert ws_charlie.receive_json()["type"] == "connected"

        caplog.clear()
        send_resp = tc.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers=_auth_headers(alice["access_token"]),
            json={"body": secret_body},
        )
        assert send_resp.status_code == 201, send_resp.text
        created_msg = send_resp.json()

        # Verify message body never appears in structured logs.
        for record in caplog.records:
            assert secret_body not in record.getMessage()
            assert secret_body not in str(record.__dict__)

        # Send a ping so RED fails immediately with "pong" instead of blocking.
        ws_alice.send_json({"v": 1, "type": "ping"})
        alice_event = _receive_event(ws_alice)
        assert alice_event["type"] == "message_created"
        bob1_event = _receive_event(ws_bob_1)
        bob2_event = _receive_event(ws_bob_2)

        for evt in (alice_event, bob1_event, bob2_event):
            assert evt["v"] == 1
            assert evt["type"] == "message_created"
            assert evt["payload"]["message"]["id"] == created_msg["id"]
            assert evt["payload"]["message"]["body"] == secret_body
            assert evt["payload"]["message"]["sender_id"] == alice["user"]["id"]
            assert evt["payload"]["message"]["sender_display_name"] == "Alice Vance"
            assert evt["payload"]["conversation"]["id"] == conv_id
            assert evt["payload"]["conversation"]["last_message_preview"] == secret_body
            assert evt["payload"]["conversation"]["last_message_sender_id"] == alice["user"]["id"]

        # Sender sees unread_count=0 and partner=Bob.
        assert alice_event["payload"]["conversation"]["unread_count"] == 0
        assert alice_event["payload"]["conversation"]["first_unread_seq"] is None
        assert alice_event["payload"]["conversation"]["partner"]["id"] == bob["user"]["id"]

        # Both of Bob's tabs see unread_count=1 and partner=Alice (0->1 DM reveal).
        for bob_evt in (bob1_event, bob2_event):
            assert bob_evt["payload"]["conversation"]["unread_count"] == 1
            assert bob_evt["payload"]["conversation"]["first_unread_seq"] == created_msg["seq"]
            assert bob_evt["payload"]["conversation"]["partner"]["id"] == alice["user"]["id"]

        # Non-participant Charlie receives zero leakage.
        ws_charlie.send_json({"v": 1, "type": "ping"})
        charlie_reply = ws_charlie.receive_json()
        assert charlie_reply["type"] == "pong"


def test_seam_events_dispatch_through_in_memory_broker(
    ws_env: tuple[FastAPI, TestClient, InMemoryRateLimiter],
) -> None:
    from datetime import UTC, datetime
    from uuid import UUID, uuid4

    from app.modules.realtime.domain.events import (
        GroupUpdatedPayload,
        MessageDeletedPayload,
        MessageEditedPayload,
        SystemNoticePayload,
        build_event_envelope,
    )

    application, tc, _ = ws_env
    alice = _register_user(
        tc,
        display_name="Alice Seam",
        username="alice_seam",
        email="alice_seam@example.com",
    )
    bob = _register_user(
        tc,
        display_name="Bob Seam",
        username="bob_seam",
        email="bob_seam@example.com",
    )
    alice_id = UUID(alice["user"]["id"])
    bob_id = UUID(bob["user"]["id"])
    conv_id = uuid4()
    msg_id = uuid4()
    now = datetime.now(UTC)

    alice_ticket = _issue_ticket(tc, alice["access_token"])
    bob_ticket = _issue_ticket(tc, bob["access_token"])

    with (
        tc.websocket_connect(
            f"/api/v1/ws?ticket={alice_ticket}",
            headers={"origin": ALLOWED_ORIGIN},
        ) as ws_alice,
        tc.websocket_connect(
            f"/api/v1/ws?ticket={bob_ticket}",
            headers={"origin": ALLOWED_ORIGIN},
        ) as ws_bob,
    ):
        assert ws_alice.receive_json()["type"] == "connected"
        assert ws_bob.receive_json()["type"] == "connected"

        broker = application.state.realtime_broker
        edited_evt = build_event_envelope(
            "message_edited",
            MessageEditedPayload(
                conversation_id=conv_id,
                message_id=msg_id,
                seq=1,
                body="Edited text",
                edited_at=now,
                affected_reply_ids=[uuid4()],
                updated_preview="Edited text",
            ),
        ).to_dict()
        deleted_evt = build_event_envelope(
            "message_deleted",
            MessageDeletedPayload(
                conversation_id=conv_id,
                message_id=msg_id,
                seq=1,
                affected_reply_ids=[uuid4()],
                updated_preview="This message was deleted",
            ),
        ).to_dict()
        group_evt = build_event_envelope(
            "group_updated",
            GroupUpdatedPayload(
                conversation_id=conv_id,
                action="renamed",
                group_name="Design Team",
                read_only_for_viewer=False,
                system_notice=SystemNoticePayload(
                    id=uuid4(),
                    seq=2,
                    text="Alice renamed the group to Design Team",
                    created_at=now,
                ),
                effective_activity_at=now,
                affected_user_ids=[alice_id],
            ),
        ).to_dict()

        delivered_edit = _call_portal(tc, broker.publish_to_user, alice_id, edited_evt)
        delivered_delete = _call_portal(tc, broker.publish_to_user, alice_id, deleted_evt)
        delivered_group = _call_portal(tc, broker.publish_to_user, alice_id, group_evt)
        assert (delivered_edit, delivered_delete, delivered_group) == (1, 1, 1)

        assert ws_alice.receive_json()["type"] == "message_edited"
        assert ws_alice.receive_json()["type"] == "message_deleted"
        assert ws_alice.receive_json()["type"] == "group_updated"

        # Bob received none of Alice's targeted seam events.
        assert bob_id != alice_id
        ws_bob.send_json({"v": 1, "type": "ping"})
        assert ws_bob.receive_json()["type"] == "pong"


def test_ws_enforces_frame_rate_limit_and_connection_limit(
    test_settings: Settings,
) -> None:
    from app.modules.realtime.api.router import MAX_CLIENT_FRAMES_PER_WINDOW
    from app.modules.realtime.infrastructure.in_memory_broker import InMemoryRealtimeBroker

    limited_broker = InMemoryRealtimeBroker(
        max_connections_per_user=1,
        max_connections_per_session=1,
        max_global_connections=10,
    )
    application = create_app(
        test_settings,
        email_sender=FakeEmailSender(),
        rate_limiter=InMemoryRateLimiter(),
        realtime_broker=limited_broker,
        ws_ticket_store=InMemoryWsTicketStore(),
    )
    with TestClient(application) as tc:
        _call_portal(tc, _truncate_db, application.state.db_engine)
        alice = _register_user(
            tc,
            display_name="Alice Limit",
            username="alice_limit",
            email="alice_limit@example.com",
        )
        t1 = _issue_ticket(tc, alice["access_token"])
        t2 = _issue_ticket(tc, alice["access_token"])

        with tc.websocket_connect(
            f"/api/v1/ws?ticket={t1}",
            headers={"origin": ALLOWED_ORIGIN},
        ) as ws1:
            assert ws1.receive_json()["type"] == "connected"
            with (
                pytest.raises(WebSocketDisconnect) as exc_conn_limit,
                tc.websocket_connect(
                    f"/api/v1/ws?ticket={t2}",
                    headers={"origin": ALLOWED_ORIGIN},
                ),
            ):
                pass
            assert exc_conn_limit.value.code == 1008

            for _ in range(MAX_CLIENT_FRAMES_PER_WINDOW):
                ws1.send_json({"v": 1, "type": "ping"})
                assert ws1.receive_json()["type"] == "pong"

            ws1.send_json({"v": 1, "type": "ping"})
            with pytest.raises(WebSocketDisconnect) as exc_frame_limit:
                ws1.receive_json()
            assert exc_frame_limit.value.code == 1008

        _call_portal(tc, _truncate_db, application.state.db_engine)
