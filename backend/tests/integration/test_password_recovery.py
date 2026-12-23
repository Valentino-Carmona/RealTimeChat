from __future__ import annotations

import asyncio
import logging
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, update

from app.core.logging import JsonFormatter
from app.core.rate_limit import InMemoryRateLimiter
from app.modules.accounts.domain.errors import EmailDeliveryError
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender
from app.modules.accounts.infrastructure.models import (
    DeviceSessionModel,
    PasswordResetTokenModel,
)
from app.modules.accounts.infrastructure.security import decode_access_token, hash_token

NEUTRAL_REQUEST_MESSAGE = (
    "If an account exists for that email address, we have sent a password recovery link. "
    "Please check your inbox."
)
NEUTRAL_INVALID_TOKEN_ERROR = {
    "error": {
        "code": "invalid_or_expired_token",
        "message": (
            "This password recovery link is invalid or has expired. Please request a new link."
        ),
        "field_errors": {},
    }
}
CONFIRM_SUCCESS_MESSAGE = "Your password has been updated. Please sign in with your new password."
NEUTRAL_RATE_LIMIT_ERROR = {
    "error": {
        "code": "rate_limited",
        "message": "Too many attempts. Please wait a moment and try again.",
        "field_errors": {},
    }
}


def _extract_reset_token(text_content: str) -> str:
    match = re.search(r"https?://\S+/reset-password\?token=([^\s]+)", text_content)
    assert match is not None, f"Recovery URL not found in email: {text_content!r}"
    parsed = urlparse(match.group(0))
    tokens = parse_qs(parsed.query).get("token", [])
    assert len(tokens) == 1 and tokens[0]
    return tokens[0]


async def _register_user(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    *,
    display_name: str = "Alex Rivera",
    username: str = "Alex_Rivera",
    email: str = "Alex@Example.com",
    password: str = " Strong!Pass1 ",
) -> dict[str, object]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "display_name": display_name,
            "username": username,
            "email": email,
            "password": password,
        },
    )
    assert resp.status_code == 201
    fake_email_sender.clear()
    return resp.json()  # type: ignore[no-any-return]


async def _login_user(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    *,
    identifier: str = "Alex_Rivera",
    password: str = " Strong!Pass1 ",
) -> dict[str, object]:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": identifier, "password": password},
    )
    assert resp.status_code == 200
    fake_email_sender.clear()
    return resp.json()  # type: ignore[no-any-return]


async def test_request_returns_byte_identical_202_for_registered_and_unregistered_emails(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    await _register_user(client, fake_email_sender, email="Alex@Example.com")

    reg_resp = await client.post(
        "/api/v1/auth/password-recovery/request",
        json={"email": "  aLeX@eXaMpLe.CoM  "},
        headers={"Origin": "https://evil.example", "Host": "evil.example"},
    )
    assert reg_resp.status_code == 202
    assert reg_resp.headers.get("cache-control") == "no-store"
    assert reg_resp.headers.get("pragma") == "no-cache"
    assert reg_resp.json() == {"message": NEUTRAL_REQUEST_MESSAGE}

    assert len(fake_email_sender.outbox) == 1
    sent = fake_email_sender.outbox[0]
    assert sent.email_type == "password_recovery"
    assert sent.to_email == "Alex@Example.com"
    assert sent.subject == "Reset your RealTimeChat password"
    assert app.state.settings.frontend_base_url in sent.text_content
    assert "evil.example" not in sent.text_content
    raw_token = _extract_reset_token(sent.text_content)

    async with app.state.session_factory() as session:
        token_row = (
            await session.execute(
                select(PasswordResetTokenModel).where(
                    PasswordResetTokenModel.token_hash == hash_token(raw_token)
                )
            )
        ).scalar_one()
        assert token_row.used_at is None
        assert token_row.superseded_at is None
        assert token_row.expires_at - token_row.issued_at == timedelta(minutes=30)

    fake_email_sender.clear()
    unreg_resp = await client.post(
        "/api/v1/auth/password-recovery/request",
        json={"email": "nobody@example.com"},
    )
    assert unreg_resp.status_code == 202
    assert unreg_resp.content == reg_resp.content
    assert fake_email_sender.outbox == []

    # Email sender failure/latency on password_recovery still returns identical 202.
    fake_email_sender.fail_with = EmailDeliveryError("Brevo down", status_code=503, retryable=True)
    fake_email_sender.delay_seconds = 0.05
    failing_resp = await client.post(
        "/api/v1/auth/password-recovery/request",
        json={"email": "alex@example.com"},
    )
    assert failing_resp.status_code == 202
    assert failing_resp.content == reg_resp.content


async def test_request_rejects_empty_and_malformed_email_with_422(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    for bad_email in ("", "   ", "not-an-email", "alex@example", "alex smith@example.com"):
        resp = await client.post(
            "/api/v1/auth/password-recovery/request",
            json={"email": bad_email},
        )
        assert resp.status_code == 422, f"Expected 422 for {bad_email!r}, got {resp.status_code}"
        body = resp.json()
        assert body["error"]["code"] == "validation_error"
        assert "email" in body["error"]["field_errors"]
    assert fake_email_sender.outbox == []


async def test_second_request_supersedes_first_token_and_works_while_signed_in(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    reg = await _register_user(client, fake_email_sender)
    access_token = str(reg["access_token"])

    first_resp = await client.post(
        "/api/v1/auth/password-recovery/request",
        json={"email": "alex@example.com"},
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert first_resp.status_code == 202
    token_1 = _extract_reset_token(fake_email_sender.outbox[0].text_content)
    fake_email_sender.clear()

    second_resp = await client.post(
        "/api/v1/auth/password-recovery/request",
        json={"email": "ALEX@example.com"},
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert second_resp.status_code == 202
    token_2 = _extract_reset_token(fake_email_sender.outbox[0].text_content)
    assert token_1 != token_2

    async with app.state.session_factory() as session:
        row_1 = (
            await session.execute(
                select(PasswordResetTokenModel).where(
                    PasswordResetTokenModel.token_hash == hash_token(token_1)
                )
            )
        ).scalar_one()
        row_2 = (
            await session.execute(
                select(PasswordResetTokenModel).where(
                    PasswordResetTokenModel.token_hash == hash_token(token_2)
                )
            )
        ).scalar_one()
        assert row_1.superseded_at is not None
        assert row_2.superseded_at is None

    val_1 = await client.post("/api/v1/auth/password-recovery/validate", json={"token": token_1})
    assert val_1.status_code == 400
    assert val_1.json() == NEUTRAL_INVALID_TOKEN_ERROR

    val_2 = await client.post("/api/v1/auth/password-recovery/validate", json={"token": token_2})
    assert val_2.status_code == 200
    assert val_2.json() == {"valid": True}


async def test_validate_is_read_only_and_rejects_invalid_states_identically(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    rate_limiter: InMemoryRateLimiter,
) -> None:
    await _register_user(client, fake_email_sender)
    await client.post("/api/v1/auth/password-recovery/request", json={"email": "alex@example.com"})
    token = _extract_reset_token(fake_email_sender.outbox[0].text_content)

    # Read-only repeated validation keeps token active.
    for _ in range(2):
        ok_resp = await client.post(
            "/api/v1/auth/password-recovery/validate",
            json={"token": token},
        )
        assert ok_resp.status_code == 200
        assert ok_resp.headers.get("cache-control") == "no-store"
        assert ok_resp.headers.get("pragma") == "no-cache"
        assert ok_resp.json() == {"valid": True}

    async with app.state.session_factory() as session:
        row = (
            await session.execute(
                select(PasswordResetTokenModel).where(
                    PasswordResetTokenModel.token_hash == hash_token(token)
                )
            )
        ).scalar_one()
        assert row.used_at is None
        assert row.superseded_at is None

    # Blank token -> 422.
    blank_resp = await client.post("/api/v1/auth/password-recovery/validate", json={"token": "   "})
    assert blank_resp.status_code == 422
    assert "token" in blank_resp.json()["error"]["field_errors"]

    # Unknown and malformed tokens -> identical 400.
    unknown_resp = await client.post(
        "/api/v1/auth/password-recovery/validate",
        json={"token": "nonexistent-token-value"},
    )
    malformed_resp = await client.post(
        "/api/v1/auth/password-recovery/validate",
        json={"token": "!!not_valid_base64!!"},
    )
    assert unknown_resp.status_code == 400
    assert unknown_resp.json() == NEUTRAL_INVALID_TOKEN_ERROR
    assert malformed_resp.content == unknown_resp.content

    # Expired at exact 30-minute boundary -> identical 400.
    async with app.state.session_factory() as session:
        now = datetime.now(UTC)
        await session.execute(
            update(PasswordResetTokenModel)
            .where(PasswordResetTokenModel.token_hash == hash_token(token))
            .values(issued_at=now - timedelta(minutes=30), expires_at=now)
        )
        await session.commit()

    expired_resp = await client.post(
        "/api/v1/auth/password-recovery/validate",
        json={"token": token},
    )
    assert expired_resp.status_code == 400
    assert expired_resp.content == unknown_resp.content

    # Used token -> identical 400.
    fake_email_sender.clear()
    await client.post("/api/v1/auth/password-recovery/request", json={"email": "alex@example.com"})
    used_token = _extract_reset_token(fake_email_sender.outbox[0].text_content)
    confirm_resp = await client.post(
        "/api/v1/auth/password-recovery/confirm",
        json={
            "token": used_token,
            "new_password": "New!Password2",
            "confirm_password": "New!Password2",
        },
    )
    assert confirm_resp.status_code == 200
    used_val_resp = await client.post(
        "/api/v1/auth/password-recovery/validate",
        json={"token": used_token},
    )
    assert used_val_resp.status_code == 400
    assert used_val_resp.content == unknown_resp.content

    # Superseded token -> identical 400.
    rate_limiter.reset_all()
    fake_email_sender.clear()
    req_a = await client.post(
        "/api/v1/auth/password-recovery/request", json={"email": "alex@example.com"}
    )
    assert req_a.status_code == 202
    superseded_token = _extract_reset_token(fake_email_sender.outbox[0].text_content)
    req_b = await client.post(
        "/api/v1/auth/password-recovery/request", json={"email": "alex@example.com"}
    )
    assert req_b.status_code == 202
    superseded_val_resp = await client.post(
        "/api/v1/auth/password-recovery/validate",
        json={"token": superseded_token},
    )
    assert superseded_val_resp.status_code == 400
    assert superseded_val_resp.content == unknown_resp.content


async def test_confirm_rejects_invalid_or_mismatched_password_without_consuming_token(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    await _register_user(client, fake_email_sender)
    await client.post("/api/v1/auth/password-recovery/request", json={"email": "alex@example.com"})
    token = _extract_reset_token(fake_email_sender.outbox[0].text_content)
    fake_email_sender.clear()

    weak_resp = await client.post(
        "/api/v1/auth/password-recovery/confirm",
        json={
            "token": token,
            "new_password": "weak ",
            "confirm_password": "different",
        },
    )
    assert weak_resp.status_code == 422
    field_errors = weak_resp.json()["error"]["field_errors"]
    assert "new_password" in field_errors
    assert "confirm_password" in field_errors

    # Token remains valid and usable.
    val_resp = await client.post("/api/v1/auth/password-recovery/validate", json={"token": token})
    assert val_resp.status_code == 200
    assert val_resp.json() == {"valid": True}

    # Trailing whitespace mismatch is also rejected without consuming token.
    ws_mismatch = await client.post(
        "/api/v1/auth/password-recovery/confirm",
        json={
            "token": token,
            "new_password": "New!Password2 ",
            "confirm_password": "New!Password2",
        },
    )
    assert ws_mismatch.status_code == 422
    assert ws_mismatch.json()["error"]["field_errors"] == {
        "confirm_password": ["Passwords do not match."]
    }

    still_valid = await client.post(
        "/api/v1/auth/password-recovery/validate", json={"token": token}
    )
    assert still_valid.status_code == 200
    assert fake_email_sender.outbox == []


async def test_confirm_updates_password_revokes_all_sessions_and_sends_non_blocking_email(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    device_a = await _register_user(client, fake_email_sender, password=" Strong!Pass1 ")
    device_b = await _login_user(client, fake_email_sender, password=" Strong!Pass1 ")
    access_a = str(device_a["access_token"])
    refresh_a = str(device_a["refresh_token"])
    access_b = str(device_b["access_token"])
    refresh_b = str(device_b["refresh_token"])

    claims_a = decode_access_token(access_a, secret_key=app.state.settings.jwt_secret_key)
    claims_b = decode_access_token(access_b, secret_key=app.state.settings.jwt_secret_key)

    await client.post("/api/v1/auth/password-recovery/request", json={"email": "alex@example.com"})
    token = _extract_reset_token(fake_email_sender.outbox[0].text_content)
    fake_email_sender.clear()

    # Non-blocking email failure/delay on password_changed still completes reset with 200.
    fake_email_sender.delay_seconds = 0.02
    confirm_resp = await client.post(
        "/api/v1/auth/password-recovery/confirm",
        json={
            "token": token,
            "new_password": " New!Password2 ",
            "confirm_password": " New!Password2 ",
        },
    )
    assert confirm_resp.status_code == 200
    assert confirm_resp.headers.get("cache-control") == "no-store"
    assert confirm_resp.headers.get("pragma") == "no-cache"
    assert confirm_resp.json() == {"message": CONFIRM_SUCCESS_MESSAGE}
    assert "access_token" not in confirm_resp.json()
    assert "refresh_token" not in confirm_resp.json()

    assert len(fake_email_sender.outbox) == 1
    changed_email = fake_email_sender.outbox[0]
    assert changed_email.email_type == "password_changed"
    assert changed_email.to_email == "Alex@Example.com"
    assert changed_email.subject == "Your RealTimeChat password was changed"

    # Both Device A and Device B are revoked immediately.
    for access, refresh in ((access_a, refresh_a), (access_b, refresh_b)):
        me_resp = await client.get(
            "/api/v1/users/me",
            headers={"Authorization": f"Bearer {access}"},
        )
        assert me_resp.status_code == 401
        ref_resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
        assert ref_resp.status_code == 401

    async with app.state.session_factory() as session:
        rows = (
            (
                await session.execute(
                    select(DeviceSessionModel).where(
                        DeviceSessionModel.id.in_([claims_a.session_id, claims_b.session_id])
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(rows) == 2
        for row in rows:
            assert row.revoked_at is not None
            assert row.revocation_reason == "password_reset"

    # Old password fails; new password (untrimmed) succeeds and preserves profile.
    old_login = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "alex_rivera", "password": " Strong!Pass1 "},
    )
    assert old_login.status_code == 401

    new_login = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "alex_rivera", "password": " New!Password2 "},
    )
    assert new_login.status_code == 200
    assert new_login.json()["user"]["display_name"] == "Alex Rivera"
    assert new_login.json()["user"]["username"] == "Alex_Rivera"
    assert new_login.json()["user"]["email"] == "Alex@Example.com"

    # Current-password reuse is allowed, still consumes token and revokes sessions.
    fake_email_sender.clear()
    await client.post("/api/v1/auth/password-recovery/request", json={"email": "alex@example.com"})
    reuse_token = _extract_reset_token(fake_email_sender.outbox[0].text_content)
    fake_email_sender.clear()
    fake_email_sender.fail_with = EmailDeliveryError("SMTP down", status_code=500, retryable=True)

    reuse_resp = await client.post(
        "/api/v1/auth/password-recovery/confirm",
        json={
            "token": reuse_token,
            "new_password": " New!Password2 ",
            "confirm_password": " New!Password2 ",
        },
    )
    assert reuse_resp.status_code == 200
    assert reuse_resp.json() == {"message": CONFIRM_SUCCESS_MESSAGE}

    reused_session_check = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {new_login.json()['access_token']}"},
    )
    assert reused_session_check.status_code == 401

    reused_validate = await client.post(
        "/api/v1/auth/password-recovery/validate",
        json={"token": reuse_token},
    )
    assert reused_validate.status_code == 400


async def test_concurrent_double_confirm_yields_one_200_and_one_400(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    reg = await _register_user(client, fake_email_sender)
    user_id = UUID(str(reg["user"]["id"]))  # type: ignore[index]

    await client.post("/api/v1/auth/password-recovery/request", json={"email": "alex@example.com"})
    token = _extract_reset_token(fake_email_sender.outbox[0].text_content)

    payload = {
        "token": token,
        "new_password": "Concurrent!Pass2",
        "confirm_password": "Concurrent!Pass2",
    }
    resp_1, resp_2 = await asyncio.gather(
        client.post("/api/v1/auth/password-recovery/confirm", json=payload),
        client.post("/api/v1/auth/password-recovery/confirm", json=payload),
    )

    statuses = sorted([resp_1.status_code, resp_2.status_code])
    assert statuses == [200, 400]
    loser = resp_1 if resp_1.status_code == 400 else resp_2
    assert loser.json() == NEUTRAL_INVALID_TOKEN_ERROR

    async with app.state.session_factory() as session:
        token_row = (
            await session.execute(
                select(PasswordResetTokenModel).where(PasswordResetTokenModel.user_id == user_id)
            )
        ).scalar_one()
        assert token_row.used_at is not None


async def test_recovery_rate_limits_are_neutral_and_symmetric(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    rate_limiter: InMemoryRateLimiter,
) -> None:
    await _register_user(client, fake_email_sender, email="alex@example.com")

    # Per-email limit (3 / 15 min) applies symmetrically to unknown and registered emails.
    for email in ("unknown@example.com", "alex@example.com"):
        rate_limiter.reset_all()
        for _ in range(3):
            ok = await client.post(
                "/api/v1/auth/password-recovery/request",
                json={"email": email},
            )
            assert ok.status_code == 202
        limited = await client.post(
            "/api/v1/auth/password-recovery/request",
            json={"email": email},
        )
        assert limited.status_code == 429
        assert int(limited.headers["retry-after"]) >= 1
        assert limited.json() == NEUTRAL_RATE_LIMIT_ERROR

    # Per-IP limit on request (5 / 15 min).
    rate_limiter.reset_all()
    for idx in range(5):
        ok = await client.post(
            "/api/v1/auth/password-recovery/request",
            json={"email": f"user{idx}@example.com"},
        )
        assert ok.status_code == 202
    req_limited = await client.post(
        "/api/v1/auth/password-recovery/request",
        json={"email": "user5@example.com"},
    )
    assert req_limited.status_code == 429
    assert req_limited.json() == NEUTRAL_RATE_LIMIT_ERROR

    # Per-IP limit on validate (20 / 15 min).
    rate_limiter.reset_all()
    for _ in range(20):
        resp = await client.post(
            "/api/v1/auth/password-recovery/validate",
            json={"token": "bad-token"},
        )
        assert resp.status_code == 400
    val_limited = await client.post(
        "/api/v1/auth/password-recovery/validate",
        json={"token": "bad-token"},
    )
    assert val_limited.status_code == 429
    assert val_limited.json() == NEUTRAL_RATE_LIMIT_ERROR

    # Per-IP limit on confirm (10 / 15 min).
    rate_limiter.reset_all()
    for _ in range(10):
        resp = await client.post(
            "/api/v1/auth/password-recovery/confirm",
            json={
                "token": "bad-token",
                "new_password": "Valid!Password1",
                "confirm_password": "Valid!Password1",
            },
        )
        assert resp.status_code == 400
    confirm_limited = await client.post(
        "/api/v1/auth/password-recovery/confirm",
        json={
            "token": "bad-token",
            "new_password": "Valid!Password1",
            "confirm_password": "Valid!Password1",
        },
    )
    assert confirm_limited.status_code == 429
    assert confirm_limited.json() == NEUTRAL_RATE_LIMIT_ERROR


async def test_logs_never_contain_raw_recovery_token_or_reset_url(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    caplog: pytest.LogCaptureFixture,
) -> None:
    formatter = JsonFormatter()
    await _register_user(client, fake_email_sender)

    with caplog.at_level(logging.INFO):
        fake_email_sender.fail_with = None
        await client.post(
            "/api/v1/auth/password-recovery/request",
            json={"email": "alex@example.com"},
        )
        raw_token = _extract_reset_token(fake_email_sender.outbox[0].text_content)

        await client.post(
            "/api/v1/auth/password-recovery/validate",
            json={"token": raw_token},
        )
        await client.post(
            "/api/v1/auth/password-recovery/confirm",
            json={
                "token": raw_token,
                "new_password": "LoggedCheck!Pass2",
                "confirm_password": "LoggedCheck!Pass2",
            },
        )

    formatted_logs = "\n".join(formatter.format(record) for record in caplog.records)
    assert raw_token not in formatted_logs
    assert "reset-password?token=" not in formatted_logs
    assert "LoggedCheck!Pass2" not in formatted_logs
