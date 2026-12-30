from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import httpx
import jwt
import pytest
from fastapi import FastAPI
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.rate_limit import InMemoryRateLimiter
from app.main import create_app
from app.modules.accounts.api.schemas import (
    PasswordRecoveryConfirmPayload,
    PasswordRecoveryRequestPayload,
)
from app.modules.accounts.application import service as service_module
from app.modules.accounts.application.service import AccountsService
from app.modules.accounts.domain.errors import InvalidOrExpiredResetTokenError
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender
from app.modules.accounts.infrastructure.models import DeviceSessionModel, UserModel
from app.modules.accounts.infrastructure.security import verify_password as original_verify


def _extract_token_from_outbox(sender: FakeEmailSender) -> str:
    recovery_emails = [m for m in sender.outbox if m.email_type == "password_recovery"]
    assert recovery_emails, "Expected at least one password_recovery email in outbox."
    last = recovery_emails[-1]
    for token in last.text_content.split():
        if "/reset-password?token=" in token:
            parsed = urlparse(token.strip(").,"))
            values = parse_qs(parsed.query).get("token")
            if values:
                return values[0]
    raise AssertionError("Could not extract recovery token from email body.")


async def test_security_headers_on_health_and_api(
    client: httpx.AsyncClient,
    migrated_database_url: str,
) -> None:
    health_resp = await client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.headers["x-content-type-options"] == "nosniff"
    assert health_resp.headers["x-frame-options"] == "DENY"
    assert health_resp.headers["referrer-policy"] == "no-referrer"
    assert "permissions-policy" in health_resp.headers

    api_resp = await client.get("/api/v1/users/me")
    assert api_resp.status_code == 401
    assert (
        api_resp.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"
    )
    assert api_resp.headers["cache-control"] == "no-store"

    prod_settings = Settings(
        _env_file=None,
        APP_ENV="production",
        DATABASE_URL="postgresql+asyncpg://prod_user:strong-secret@db.internal:5432/app",
        JWT_SECRET_KEY="p" * 32,
        CORS_ALLOWED_ORIGINS="https://chat.example.com",
        FRONTEND_BASE_URL="https://chat.example.com",
        EMAIL_PROVIDER="brevo",
        BREVO_API_KEY="xkeysib-test-placeholder",
        EMAIL_FROM_ADDRESS="no-reply@example.com",
    )
    prod_app = create_app(prod_settings, email_sender=FakeEmailSender())
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=prod_app),
            base_url="https://testserver",
        ) as prod_client:
            me_resp = await prod_client.get("/api/v1/users/me")
            assert me_resp.headers["strict-transport-security"] == (
                "max-age=31536000; includeSubDomains"
            )
    finally:
        await prod_app.state.db_engine.dispose()


async def test_login_toctou_rejected_when_password_reset_completes_during_argon2(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    email = "toctou@example.com"
    old_pass = "OldPassword!2026"
    new_pass = "NewPassword!2026"

    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Toctou User",
            "username": "toctou_user",
            "email": email,
            "password": old_pass,
        },
    )
    assert reg.status_code == 201
    user_id = reg.json()["user"]["id"]

    rec_req = await client.post("/api/v1/auth/password-recovery/request", json={"email": email})
    assert rec_req.status_code == 202
    raw_token = _extract_token_from_outbox(fake_email_sender)

    entered_verify = asyncio.Event()
    resume_verify = asyncio.Event()

    async def paused_verify(password: str, password_hash: str) -> bool:
        result = await original_verify(password, password_hash)
        entered_verify.set()
        await resume_verify.wait()
        return result

    monkeypatch.setattr(service_module, "verify_password", paused_verify)

    login_task = asyncio.create_task(
        client.post("/api/v1/auth/login", json={"identifier": email, "password": old_pass})
    )
    await asyncio.wait_for(entered_verify.wait(), timeout=5)

    confirm = await client.post(
        "/api/v1/auth/password-recovery/confirm",
        json={"token": raw_token, "new_password": new_pass, "confirm_password": new_pass},
    )
    assert confirm.status_code == 200

    resume_verify.set()
    login_resp = await login_task
    assert login_resp.status_code == 401

    active_sessions = (
        (
            await db_session.execute(
                select(DeviceSessionModel).where(
                    DeviceSessionModel.user_id == user_id,
                    DeviceSessionModel.revoked_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    assert active_sessions == []


async def test_concurrent_password_recovery_request_and_confirm_no_deadlock(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    email = "deadlock@example.com"
    old_pass = "OldPassword!2026"
    new_pass = "NewPassword!2026"

    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Lock User",
            "username": "lock_user",
            "email": email,
            "password": old_pass,
        },
    )
    assert reg.status_code == 201

    rec_req = await client.post("/api/v1/auth/password-recovery/request", json={"email": email})
    assert rec_req.status_code == 202
    raw_token = _extract_token_from_outbox(fake_email_sender)

    limiter = InMemoryRateLimiter()
    session_factory = app.state.session_factory
    settings: Settings = app.state.settings

    async def run_request() -> str:
        async with session_factory() as s1:
            svc = AccountsService(session=s1, settings=settings, rate_limiter=limiter)
            await svc.request_password_recovery(
                PasswordRecoveryRequestPayload(email=email),
                client_ip="127.0.0.1",
            )
            return "request_ok"

    async def run_confirm() -> str:
        async with session_factory() as s2:
            svc = AccountsService(session=s2, settings=settings, rate_limiter=limiter)
            try:
                await svc.confirm_password_recovery(
                    PasswordRecoveryConfirmPayload(
                        token=raw_token,
                        new_password=new_pass,
                        confirm_password=new_pass,
                    ),
                    client_ip="127.0.0.2",
                )
                return "confirm_ok"
            except InvalidOrExpiredResetTokenError:
                return "confirm_superseded"

    results = await asyncio.gather(run_request(), run_confirm())
    assert "request_ok" in results
    assert set(results).issubset({"request_ok", "confirm_ok", "confirm_superseded"})


async def test_custom_access_token_ttl_propagates(
    migrated_database_url: str,
) -> None:
    custom_settings = Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL=migrated_database_url,
        DATABASE_MIGRATION_URL=migrated_database_url,
        JWT_SECRET_KEY="custom-ttl-jwt-secret-key-at-least-32-chars",
        JWT_ACCESS_TOKEN_TTL_SECONDS=300,
        EMAIL_PROVIDER="stub",
    )
    custom_app = create_app(custom_settings, email_sender=FakeEmailSender())
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=custom_app),
            base_url="http://testserver",
        ) as c:
            email = f"ttl-{int(datetime.now(UTC).timestamp() * 1000)}@example.com"
            reg = await c.post(
                "/api/v1/auth/register",
                json={
                    "display_name": "TTL User",
                    "username": "ttl_user_check",
                    "email": email,
                    "password": "StrongPassword!2026",
                },
            )
            assert reg.status_code == 201
            body = reg.json()
            assert body["expires_in"] == 300
            claims = jwt.decode(
                body["access_token"],
                custom_settings.jwt_secret_key,
                algorithms=["HS256"],
                options={"verify_exp": False},
            )
            assert claims["exp"] - claims["iat"] == 300
    finally:
        await custom_app.state.db_engine.dispose()


async def test_register_rejects_non_ascii_email_u0130_with_422(
    client: httpx.AsyncClient,
) -> None:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Unicode Email",
            "username": "unicode_email_u",
            "email": "\u0130@example.com",
            "password": "StrongPassword!2026",
        },
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "validation_error"
    assert "email" in body["error"]["field_errors"]


async def test_hardening_indexes_updated_at_trigger_and_temporal_checks(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    index_rows = (
        (
            await db_session.execute(
                text(
                    "SELECT indexname FROM pg_indexes "
                    "WHERE schemaname = 'public' AND indexname IN ("
                    "'idx_device_sessions_user_id',"
                    "'idx_device_sessions_expires_at',"
                    "'idx_password_reset_tokens_user_id',"
                    "'idx_password_reset_tokens_expires_at'"
                    ")"
                )
            )
        )
        .scalars()
        .all()
    )
    assert set(index_rows) == {
        "idx_device_sessions_user_id",
        "idx_device_sessions_expires_at",
        "idx_password_reset_tokens_user_id",
        "idx_password_reset_tokens_expires_at",
    }

    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Trigger User",
            "username": "trigger_user",
            "email": "trigger@example.com",
            "password": "StrongPassword!2026",
        },
    )
    assert reg.status_code == 201
    user_id = UUID(reg.json()["user"]["id"])

    user_row = (
        await db_session.execute(select(UserModel).where(UserModel.id == user_id))
    ).scalar_one()
    initial_updated_at = user_row.updated_at - timedelta(seconds=1)
    await db_session.execute(
        update(UserModel).where(UserModel.id == user_id).values(updated_at=initial_updated_at)
    )
    await db_session.commit()
    await db_session.execute(
        update(UserModel).where(UserModel.id == user_id).values(display_name="Trigger Updated")
    )
    await db_session.commit()
    db_session.expire_all()

    refreshed = (
        await db_session.execute(select(UserModel).where(UserModel.id == user_id))
    ).scalar_one()
    assert refreshed.updated_at > initial_updated_at

    now = datetime.now(UTC)
    bad_session = DeviceSessionModel(
        user_id=user_id,
        refresh_token_hash="a" * 64,
        created_at=now,
        last_activity_at=now,
        expires_at=now - timedelta(minutes=1),
    )
    db_session.add(bad_session)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()
