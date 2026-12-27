from __future__ import annotations

import json
import logging
from io import StringIO
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.logging import JsonFormatter, configure_logging, redact_sensitive_data
from app.main import create_app
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender


def _valid_prod_env(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "APP_ENV": "production",
        "DATABASE_URL": "postgresql+asyncpg://prod_user:strong-secret@db.internal:5432/app",
        "DATABASE_MIGRATION_URL": "postgresql+asyncpg://prod_user:strong-secret@db.internal:5432/app",
        "JWT_SECRET_KEY": "a" * 32,
        "CORS_ALLOWED_ORIGINS": "https://chat.example.com",
        "FRONTEND_BASE_URL": "https://chat.example.com",
        "EMAIL_PROVIDER": "brevo",
        "BREVO_API_KEY": "xkeysib-test-key",
        "EMAIL_FROM_ADDRESS": "no-reply@example.com",
        "EMAIL_FROM_NAME": "RealTimeChat",
    }
    base.update(overrides)
    return base


def test_settings_defaults_session_inactivity_days_to_30() -> None:
    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL="postgresql+asyncpg://user:pass@localhost:5432/test",
        JWT_SECRET_KEY="test-secret-key",
        EMAIL_PROVIDER="stub",
    )
    assert settings.session_inactivity_days == 30
    assert settings.trust_proxy_headers is False


def test_settings_allows_stub_email_in_test_env() -> None:
    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL="postgresql+asyncpg://user:pass@localhost:5432/test",
        JWT_SECRET_KEY="short-test-key",
        EMAIL_PROVIDER="stub",
    )
    assert settings.app_env == "test"
    assert settings.email_provider == "stub"


@pytest.mark.parametrize("env_name", ["development", "staging", "production"])
def test_settings_refuses_non_brevo_provider_outside_test(env_name: str) -> None:
    with pytest.raises(ValidationError, match="brevo"):
        Settings(_env_file=None, **_valid_prod_env(APP_ENV=env_name, EMAIL_PROVIDER="stub"))


@pytest.mark.parametrize("missing_value", ["", "   "])
@pytest.mark.parametrize("field_name", ["BREVO_API_KEY", "EMAIL_FROM_ADDRESS"])
def test_settings_requires_brevo_credentials_outside_test(
    field_name: str, missing_value: str
) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **_valid_prod_env(**{field_name: missing_value}))


@pytest.mark.parametrize("env_name", ["development", "staging", "production"])
def test_settings_requires_jwt_secret_min_32_chars_outside_test(env_name: str) -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(_env_file=None, **_valid_prod_env(APP_ENV=env_name, JWT_SECRET_KEY="x" * 31))


def test_settings_accepts_valid_non_test_configuration() -> None:
    settings = Settings(_env_file=None, **_valid_prod_env())
    assert settings.app_env == "production"
    assert settings.email_provider == "brevo"
    assert settings.cors_origins_list == ["https://chat.example.com"]


def test_settings_parses_multiple_cors_origins() -> None:
    settings = Settings(
        _env_file=None,
        **_valid_prod_env(CORS_ALLOWED_ORIGINS="https://a.example.com, https://b.example.com/ , "),
    )
    assert settings.cors_origins_list == ["https://a.example.com", "https://b.example.com"]


async def test_production_disables_docs_redoc_and_openapi_json() -> None:
    import httpx
    from sqlalchemy.ext.asyncio import AsyncEngine

    from app.main import create_app

    prod_settings = Settings(_env_file=None, **_valid_prod_env())
    prod_app = create_app(prod_settings)
    engine: AsyncEngine = prod_app.state.db_engine
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=prod_app),
            base_url="http://testserver",
        ) as client:
            for path in ("/docs", "/redoc", "/openapi.json"):
                resp = await client.get(path)
                assert resp.status_code == 404, f"{path} returned {resp.status_code}"
    finally:
        await engine.dispose()


async def test_request_input_length_and_body_size_limits() -> None:
    import httpx
    from pydantic import ValidationError
    from sqlalchemy.ext.asyncio import AsyncEngine

    from app.main import MAX_REQUEST_BODY_BYTES, create_app
    from app.modules.accounts.api.schemas import LoginRequest
    from app.modules.messaging.api.schemas import (
        MAX_MESSAGE_BODY_RAW_LENGTH,
        SendMessageRequest,
    )

    with pytest.raises(ValidationError):
        SendMessageRequest(body="a" * (MAX_MESSAGE_BODY_RAW_LENGTH + 1))

    with pytest.raises(ValidationError):
        LoginRequest(identifier="alice@example.com", password="x" * 129)

    assert SendMessageRequest(body="a" * MAX_MESSAGE_BODY_RAW_LENGTH).body
    assert LoginRequest(identifier="alice@example.com", password="x" * 128).password

    prod_settings = Settings(_env_file=None, **_valid_prod_env())
    test_app = create_app(prod_settings)
    engine: AsyncEngine = test_app.state.db_engine
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=test_app),
            base_url="http://testserver",
        ) as client:
            oversized = b'{"identifier":"a","password":"' + b"x" * (MAX_REQUEST_BODY_BYTES + 10)
            resp = await client.post(
                "/api/v1/auth/login",
                content=oversized,
                headers={"Content-Type": "application/json"},
            )
            assert resp.status_code == 413
            assert resp.json()["error"]["code"] == "payload_too_large"

            async def chunked_oversized() -> Any:
                chunk = b"x" * (MAX_REQUEST_BODY_BYTES // 2 + 1024)
                yield chunk
                yield chunk

            chunked_resp = await client.post(
                "/api/v1/auth/login",
                content=chunked_oversized(),
                headers={"Content-Type": "application/json"},
            )
            assert chunked_resp.status_code == 413
            assert chunked_resp.json()["error"]["code"] == "payload_too_large"
            assert chunked_resp.headers.get("X-Content-Type-Options") == "nosniff"
    finally:
        await engine.dispose()


def test_json_formatter_redacts_sensitive_fields_and_tokens() -> None:
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())

    logger = logging.getLogger("test.redaction")
    logger.handlers.clear()
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    raw_jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjMifQ.signature123"
    logger.info(
        "auth event with reset link https://chat.example.com/reset-password?token=secretTok999 "
        "and bearer %s",
        raw_jwt,
        extra={
            "event": "auth_debug",
            "password": "SuperSecret!Password1",
            "refresh_token": "raw-refresh-token-value",
            "token": "raw-recovery-token-value",
            "access_token": raw_jwt,
            "api_key": "xkeysib-super-secret",
            "nested": {
                "authorization": f"Bearer {raw_jwt}",
                "new_password": "AnotherSecret!Password2",
                "reset_url": "https://chat.example.com/reset-password?token=abc",
                "safe_field": "ok",
            },
            "email_type": "password_recovery",
        },
    )

    payload = json.loads(stream.getvalue().strip())
    assert payload["event"] == "auth_debug"
    assert payload["email_type"] == "password_recovery"
    assert payload["password"] == "[REDACTED]"
    assert payload["refresh_token"] == "[REDACTED]"
    assert payload["token"] == "[REDACTED]"
    assert payload["access_token"] == "[REDACTED]"
    assert payload["api_key"] == "[REDACTED]"
    assert payload["nested"]["authorization"] == "[REDACTED]"
    assert payload["nested"]["new_password"] == "[REDACTED]"
    assert payload["nested"]["reset_url"] == "[REDACTED]"
    assert payload["nested"]["safe_field"] == "ok"

    serialized = stream.getvalue()
    assert "SuperSecret!Password1" not in serialized
    assert "AnotherSecret!Password2" not in serialized
    assert "raw-refresh-token-value" not in serialized
    assert "raw-recovery-token-value" not in serialized
    assert "xkeysib-super-secret" not in serialized
    assert "secretTok999" not in serialized
    assert raw_jwt not in serialized


def test_redact_sensitive_data_preserves_non_sensitive_scalars() -> None:
    cleaned = redact_sensitive_data(
        {
            "attempt": 2,
            "status_code": 200,
            "outcome": "sent",
            "brevo_api_key": "secret",
            "items": [{"confirm_password": "pw", "label": "safe"}],
        }
    )
    assert cleaned == {
        "attempt": 2,
        "status_code": 200,
        "outcome": "sent",
        "brevo_api_key": "[REDACTED]",
        "items": [{"confirm_password": "[REDACTED]", "label": "safe"}],
    }


def test_configure_logging_installs_json_formatter() -> None:
    configure_logging("INFO")
    root = logging.getLogger()
    assert any(isinstance(h.formatter, JsonFormatter) for h in root.handlers)


def test_settings_rejects_placeholder_jwt_secret_outside_test() -> None:
    with pytest.raises(ValidationError, match="placeholder"):
        Settings(
            _env_file=None,
            **_valid_prod_env(
                JWT_SECRET_KEY="replace-with-a-random-string-at-least-32-characters-long"
            ),
        )


def test_settings_rejects_wildcard_cors_outside_test() -> None:
    with pytest.raises(ValidationError, match="wildcard"):
        Settings(_env_file=None, **_valid_prod_env(CORS_ALLOWED_ORIGINS="*"))


@pytest.mark.parametrize("env_name", ["staging", "production"])
def test_settings_requires_https_urls_in_staging_and_production(env_name: str) -> None:
    with pytest.raises(ValidationError, match="https://"):
        Settings(
            _env_file=None,
            **_valid_prod_env(APP_ENV=env_name, FRONTEND_BASE_URL="http://chat.example.com"),
        )
    with pytest.raises(ValidationError, match="https://"):
        Settings(
            _env_file=None,
            **_valid_prod_env(APP_ENV=env_name, CORS_ALLOWED_ORIGINS="http://chat.example.com"),
        )


@pytest.mark.parametrize("env_name", ["staging", "production"])
def test_settings_rejects_default_local_db_credentials_in_staging_and_production(
    env_name: str,
) -> None:
    with pytest.raises(ValidationError, match="default local dev credentials"):
        Settings(
            _env_file=None,
            **_valid_prod_env(
                APP_ENV=env_name,
                DATABASE_URL="postgresql+asyncpg://realtimechat:realtimechat@localhost:5432/realtimechat",
            ),
        )


def test_settings_accepts_custom_access_token_ttl() -> None:
    settings = Settings(
        _env_file=None,
        **_valid_prod_env(JWT_ACCESS_TOKEN_TTL_SECONDS=300),
    )
    assert settings.jwt_access_token_ttl_seconds == 300


def test_json_formatter_redacts_message_body() -> None:
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())

    logger = logging.getLogger("test.message_body_redaction")
    logger.handlers.clear()
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    secret_text = "private hello world message content"
    logger.info(
        "message event",
        extra={
            "event": "message_sent",
            "message_body": secret_text,
            "nested": {"message_body": secret_text, "conversation_id": "abc"},
        },
    )

    serialized = stream.getvalue()
    payload = json.loads(serialized.strip())
    assert payload["event"] == "message_sent"
    assert payload["message_body"] == "[REDACTED]"
    assert payload["nested"]["message_body"] == "[REDACTED]"
    assert payload["nested"]["conversation_id"] == "abc"
    assert secret_text not in serialized


def test_json_formatter_redacts_websocket_ticket() -> None:
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())

    logger = logging.getLogger("test.ws_ticket_redaction")
    logger.handlers.clear()
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    raw_ticket = "ws-ticket-secret-value-123"
    logger.info(
        "ws handshake /api/v1/ws?ticket=%s&v=1",
        raw_ticket,
        extra={
            "event": "ws_debug",
            "ticket": raw_ticket,
            "ws_ticket": raw_ticket,
        },
    )

    serialized = stream.getvalue()
    payload = json.loads(serialized.strip())
    assert payload["ticket"] == "[REDACTED]"
    assert payload["ws_ticket"] == "[REDACTED]"
    assert "ticket=[REDACTED]&v=1" in payload["message"]
    assert raw_ticket not in serialized
    assert redact_sensitive_data(f"/api/v1/ws?ticket={raw_ticket}") == (
        "/api/v1/ws?ticket=[REDACTED]"
    )


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/users/search",
        "/api/v1/conversations",
        "/api/v1/conversations/dm",
        "/api/v1/conversations/00000000-0000-0000-0000-000000000001/messages",
    ],
)
async def test_security_headers_set_no_store_on_directory_and_conversations(path: str) -> None:
    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL="postgresql+asyncpg://user:pass@localhost:5432/test",
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-chars",
        EMAIL_PROVIDER="stub",
    )
    app = create_app(settings, email_sender=FakeEmailSender())
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get(path)
    finally:
        await app.state.db_engine.dispose()

    assert response.headers.get("Cache-Control") == "no-store"
    assert response.headers.get("Pragma") == "no-cache"
