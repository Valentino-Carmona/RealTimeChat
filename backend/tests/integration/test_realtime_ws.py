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
        tc.portal.call(_truncate_db, application.state.db_engine)
        try:
            yield application, tc, limiter
        finally:
            tc.portal.call(_truncate_db, application.state.db_engine)
            email_sender.clear()
            limiter.reset_all()


async def _truncate_db(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.execute(text(TRUNCATE_SQL))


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
        tc.portal.call(_truncate_db, application.state.db_engine)
        alice = _register_user(
            tc,
            display_name="Alice",
            username="alice_exp",
            email="alice_exp@example.com",
        )
        expired_ticket = _issue_ticket(tc, alice["access_token"])
        with pytest.raises(WebSocketDisconnect) as exc_expired:
            with tc.websocket_connect(
                f"/api/v1/ws?ticket={expired_ticket}",
                headers={"origin": ALLOWED_ORIGIN},
            ):
                pass
        assert exc_expired.value.code == 4401
        tc.portal.call(_truncate_db, application.state.db_engine)

    # Verify missing, unknown, and reused tickets on a normal TTL store.
    normal_app = create_app(
        test_settings,
        email_sender=FakeEmailSender(),
        rate_limiter=InMemoryRateLimiter(),
        ws_ticket_store=InMemoryWsTicketStore(),
    )
    with TestClient(normal_app) as tc:
        tc.portal.call(_truncate_db, normal_app.state.db_engine)
        alice = _register_user(
            tc,
            display_name="Alice",
            username="alice_reuse",
            email="alice_reuse@example.com",
        )
        for bad_path in ("/api/v1/ws", "/api/v1/ws?ticket=not-a-real-ticket"):
            with pytest.raises(WebSocketDisconnect) as exc_bad:
                with tc.websocket_connect(bad_path, headers={"origin": ALLOWED_ORIGIN}):
                    pass
            assert exc_bad.value.code == 4401

        ticket = _issue_ticket(tc, alice["access_token"])
        with tc.websocket_connect(
            f"/api/v1/ws?ticket={ticket}",
            headers={"origin": ALLOWED_ORIGIN},
        ) as ws:
            assert ws.receive_json()["type"] == "connected"

        with pytest.raises(WebSocketDisconnect) as exc_reused:
            with tc.websocket_connect(
                f"/api/v1/ws?ticket={ticket}",
                headers={"origin": ALLOWED_ORIGIN},
            ):
                pass
        assert exc_reused.value.code == 4401
        tc.portal.call(_truncate_db, normal_app.state.db_engine)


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

    with pytest.raises(WebSocketDisconnect) as exc_origin:
        with tc.websocket_connect(
            f"/api/v1/ws?ticket={ticket}",
            headers={"origin": "https://evil.example.com"},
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
        with pytest.raises(WebSocketDisconnect) as exc_missing:
            with prod_tc.websocket_connect("/api/v1/ws?ticket=any"):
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

    with pytest.raises(WebSocketDisconnect) as exc_revoked:
        with tc.websocket_connect(
            f"/api/v1/ws?ticket={ticket}",
            headers={"origin": ALLOWED_ORIGIN},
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

        tc.portal.call(_backdate_last_rotated_at, application.state.db_engine)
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

