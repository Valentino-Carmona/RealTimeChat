from __future__ import annotations

import httpx
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings
from app.core.rate_limit import REGISTER_IP_RULE
from app.main import create_app


async def test_health_returns_200_ok_with_real_postgres(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers.get("x-content-type-options") == "nosniff"


async def test_health_returns_503_when_database_is_unavailable(test_settings: Settings) -> None:
    broken_settings = test_settings.model_copy(
        update={
            "database_url": "postgresql+asyncpg://invalid:invalid@127.0.0.1:1/nonexistent",
        }
    )
    broken_app = create_app(broken_settings)
    engine: AsyncEngine = broken_app.state.db_engine
    try:
        transport = httpx.ASGITransport(app=broken_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
            response = await c.get("/health")
    finally:
        await engine.dispose()

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


async def test_auth_and_me_paths_send_no_store_and_nosniff_headers(
    client: httpx.AsyncClient,
) -> None:
    for path in ("/api/v1/auth/missing", "/api/v1/users/me"):
        response = await client.get(path)
        assert response.headers.get("cache-control") == "no-store"
        assert response.headers.get("pragma") == "no-cache"
        assert response.headers.get("x-content-type-options") == "nosniff"


async def test_cors_allowlist_and_retry_after_exposed(client: httpx.AsyncClient) -> None:
    allowed = await client.options(
        "/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert allowed.headers.get("access-control-allow-credentials") is None

    exposed = await client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert exposed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    expose_header = exposed.headers.get("access-control-expose-headers", "").lower()
    assert "retry-after" in expose_header

    disallowed = await client.get("/health", headers={"Origin": "https://evil.example.com"})
    assert disallowed.headers.get("access-control-allow-origin") is None


async def test_test_outbox_mounted_only_when_test_env_and_stub_provider(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    assert app.state.settings.app_env == "test"
    assert app.state.settings.email_provider == "stub"

    list_resp = await client.get("/api/v1/__test__/outbox")
    assert list_resp.status_code == 200
    assert list_resp.json() == []

    clear_resp = await client.delete("/api/v1/__test__/outbox")
    assert clear_resp.status_code == 204

    rate_limiter = app.state.rate_limiter
    rate_limiter.record_hit("register:ip:127.0.0.1", REGISTER_IP_RULE)
    assert rate_limiter.peek("register:ip:127.0.0.1", REGISTER_IP_RULE).allowed is True
    for _ in range(REGISTER_IP_RULE.max_attempts):
        rate_limiter.record_hit("register:ip:127.0.0.1", REGISTER_IP_RULE)
    assert rate_limiter.peek("register:ip:127.0.0.1", REGISTER_IP_RULE).allowed is False

    reset_resp = await client.delete("/api/v1/__test__/rate-limits")
    assert reset_resp.status_code == 204
    assert rate_limiter.peek("register:ip:127.0.0.1", REGISTER_IP_RULE).allowed is True


async def test_test_outbox_returns_404_when_email_provider_is_brevo(
    migrated_database_url: str,
) -> None:
    brevo_test_settings = Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL=migrated_database_url,
        JWT_SECRET_KEY="x" * 32,
        EMAIL_PROVIDER="brevo",
        BREVO_API_KEY="xkeysib-dummy",
        EMAIL_FROM_ADDRESS="no-reply@example.com",
    )
    other_app = create_app(brevo_test_settings)
    engine: AsyncEngine = other_app.state.db_engine
    try:
        transport = httpx.ASGITransport(app=other_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
            response = await c.get("/api/v1/__test__/outbox")
            rate_reset_response = await c.delete("/api/v1/__test__/rate-limits")
    finally:
        await engine.dispose()

    assert response.status_code == 404
    assert rate_reset_response.status_code == 404


async def test_test_outbox_returns_404_outside_test_env() -> None:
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
    engine: AsyncEngine = prod_app.state.db_engine
    try:
        transport = httpx.ASGITransport(app=prod_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
            response = await c.get("/api/v1/__test__/outbox")
            rate_reset_response = await c.delete("/api/v1/__test__/rate-limits")
    finally:
        await engine.dispose()

    assert response.status_code == 404
    assert rate_reset_response.status_code == 404


async def test_realtime_state_and_search_ws_ticket_no_store_headers(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    from app.modules.realtime.infrastructure.in_memory_broker import InMemoryRealtimeBroker
    from app.modules.realtime.infrastructure.ticket_store import InMemoryWsTicketStore

    assert isinstance(app.state.realtime_broker, InMemoryRealtimeBroker)
    assert isinstance(app.state.ws_ticket_store, InMemoryWsTicketStore)

    for path in ("/api/v1/search", "/api/v1/auth/ws-ticket"):
        response = await client.get(path)
        assert response.headers.get("cache-control") == "no-store"
        assert response.headers.get("pragma") == "no-cache"
        assert response.headers.get("x-content-type-options") == "nosniff"
