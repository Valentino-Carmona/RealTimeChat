from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
from fastapi import FastAPI
from sqlalchemy import select, update

from app.modules.accounts.domain.errors import EmailDeliveryError
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender
from app.modules.accounts.infrastructure.models import DeviceSessionModel
from app.modules.accounts.infrastructure.security import decode_access_token, hash_token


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


async def test_login_mixed_case_identifier_preserves_password_and_sends_alert(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    await _register_user(client, fake_email_sender)

    by_username = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "  aLeX_rIvErA  ", "password": " Strong!Pass1 "},
    )
    assert by_username.status_code == 200
    assert by_username.headers.get("cache-control") == "no-store"
    assert by_username.headers.get("pragma") == "no-cache"

    username_body = by_username.json()
    assert username_body["token_type"] == "bearer"
    assert username_body["expires_in"] == 900
    assert username_body["user"]["username"] == "Alex_Rivera"
    assert username_body["user"]["email"] == "Alex@Example.com"
    assert len(fake_email_sender.outbox) == 1
    assert fake_email_sender.outbox[0].email_type == "sign_in_alert"
    assert fake_email_sender.outbox[0].to_email == "Alex@Example.com"

    fake_email_sender.clear()
    by_email = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "ALEX@example.COM", "password": " Strong!Pass1 "},
    )
    assert by_email.status_code == 200
    email_body = by_email.json()
    assert email_body["user"]["id"] == username_body["user"]["id"]
    assert email_body["refresh_token"] != username_body["refresh_token"]
    assert len(fake_email_sender.outbox) == 1
    assert fake_email_sender.outbox[0].email_type == "sign_in_alert"

    trimmed_password = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "alex_rivera", "password": "Strong!Pass1"},
    )
    assert trimmed_password.status_code == 401
    assert trimmed_password.json()["error"]["code"] == "invalid_credentials"

    claims = decode_access_token(
        email_body["access_token"],
        secret_key=app.state.settings.jwt_secret_key,
    )
    async with app.state.session_factory() as session:
        session_row = (
            await session.execute(
                select(DeviceSessionModel).where(DeviceSessionModel.id == claims.session_id)
            )
        ).scalar_one()
        assert session_row.refresh_token_hash == hash_token(email_body["refresh_token"])
        assert session_row.revoked_at is None


async def test_login_succeeds_when_sign_in_alert_email_fails_or_is_slow(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    await _register_user(client, fake_email_sender)

    fake_email_sender.fail_with = EmailDeliveryError(
        "Brevo unavailable", status_code=503, retryable=True
    )
    failed_email_resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "alex_rivera", "password": " Strong!Pass1 "},
    )
    assert failed_email_resp.status_code == 200
    assert fake_email_sender.outbox == []

    fake_email_sender.clear()
    fake_email_sender.delay_seconds = 0.25
    slow_email_resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "alex@example.com", "password": " Strong!Pass1 "},
    )
    assert slow_email_resp.status_code == 200
    assert len(fake_email_sender.outbox) == 1
    assert fake_email_sender.outbox[0].email_type == "sign_in_alert"


async def test_login_blank_fields_return_422_without_incrementing_fail_counter(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    await _register_user(client, fake_email_sender)

    for payload in [
        {"identifier": "   ", "password": " Strong!Pass1 "},
        {"identifier": "alex_rivera", "password": ""},
        {"identifier": "", "password": ""},
    ]:
        resp = await client.post("/api/v1/auth/login", json=payload)
        assert resp.status_code == 422
        err = resp.json()["error"]
        assert err["code"] == "validation_error"
        assert err["field_errors"]

    for _ in range(4):
        bad = await client.post(
            "/api/v1/auth/login",
            json={"identifier": "alex_rivera", "password": "wrong"},
        )
        assert bad.status_code == 401

    still_allowed = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "alex_rivera", "password": " Strong!Pass1 "},
    )
    assert still_allowed.status_code == 200


async def test_login_whitespace_only_password_returns_401_and_increments_fail_counter(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    await _register_user(client, fake_email_sender)

    for _ in range(5):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"identifier": "alex_rivera", "password": "   "},
        )
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "invalid_credentials"

    throttled = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "ALEX_RIVERA", "password": " Strong!Pass1 "},
    )
    assert throttled.status_code == 429
    retry_after = throttled.headers.get("retry-after")
    assert retry_after is not None and int(retry_after) >= 1
    assert throttled.json() == {
        "error": {
            "code": "rate_limited",
            "message": "Too many attempts. Please wait a moment and try again.",
            "field_errors": {},
        }
    }


async def test_login_wrong_password_and_unknown_identifier_are_byte_identical(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    await _register_user(client, fake_email_sender)

    wrong_pw = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "alex_rivera", "password": "Wrong!Password1"},
    )
    unknown = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "nobody_here", "password": "Wrong!Password1"},
    )

    assert wrong_pw.status_code == 401
    assert unknown.status_code == 401
    assert wrong_pw.content == unknown.content
    assert wrong_pw.json() == {
        "error": {
            "code": "invalid_credentials",
            "message": "Invalid username, email, or password.",
            "field_errors": {},
        }
    }


async def test_login_symmetric_rate_limit_for_unknown_identifier(
    client: httpx.AsyncClient,
) -> None:
    for _ in range(5):
        unknown_fail = await client.post(
            "/api/v1/auth/login",
            json={"identifier": "ghost_user", "password": "Wrong!Password1"},
        )
        assert unknown_fail.status_code == 401

    unknown_throttled = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "GHOST_USER", "password": "Wrong!Password1"},
    )
    assert unknown_throttled.status_code == 429
    assert unknown_throttled.json() == {
        "error": {
            "code": "rate_limited",
            "message": "Too many attempts. Please wait a moment and try again.",
            "field_errors": {},
        }
    }


async def test_login_fail_counter_resets_on_success(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    await _register_user(client, fake_email_sender)

    for _ in range(4):
        known_fail = await client.post(
            "/api/v1/auth/login",
            json={"identifier": "alex_rivera", "password": "Wrong!Password1"},
        )
        assert known_fail.status_code == 401

    success = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "ALEX_RIVERA", "password": " Strong!Pass1 "},
    )
    assert success.status_code == 200

    # After success resets the composite counter, 5 more failures are allowed before 429.
    for _ in range(5):
        fail_again = await client.post(
            "/api/v1/auth/login",
            json={"identifier": "alex_rivera", "password": "Wrong!Password1"},
        )
        assert fail_again.status_code == 401

    throttled_after = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "alex_rivera", "password": "Wrong!Password1"},
    )
    assert throttled_after.status_code == 429


async def test_refresh_rotates_token_and_extends_expires_at_by_30_days(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    reg = await _register_user(client, fake_email_sender)
    old_refresh = str(reg["refresh_token"])
    claims = decode_access_token(
        str(reg["access_token"]),
        secret_key=app.state.settings.jwt_secret_key,
    )

    past_activity = datetime.now(UTC) - timedelta(days=10)
    async with app.state.session_factory() as session:
        await session.execute(
            update(DeviceSessionModel)
            .where(DeviceSessionModel.id == claims.session_id)
            .values(
                created_at=past_activity,
                last_activity_at=past_activity,
                expires_at=past_activity + timedelta(days=30),
            )
        )
        await session.commit()

    before = datetime.now(UTC)
    resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    after = datetime.now(UTC)

    assert resp.status_code == 200
    assert resp.headers.get("cache-control") == "no-store"
    body = resp.json()
    new_refresh = body["refresh_token"]
    assert new_refresh != old_refresh
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 900
    assert body["user"]["username"] == "Alex_Rivera"

    async with app.state.session_factory() as session:
        row = (
            await session.execute(
                select(DeviceSessionModel).where(DeviceSessionModel.id == claims.session_id)
            )
        ).scalar_one()
        assert row.refresh_token_hash == hash_token(new_refresh)
        assert row.previous_refresh_token_hash == hash_token(old_refresh)
        assert row.last_rotated_at is not None
        assert row.revoked_at is None
        assert before + timedelta(days=30) - timedelta(seconds=2) <= row.expires_at
        assert row.expires_at <= after + timedelta(days=30) + timedelta(seconds=2)


async def test_refresh_previous_token_within_15s_returns_409_without_revoking(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    reg = await _register_user(client, fake_email_sender)
    old_refresh = str(reg["refresh_token"])
    claims = decode_access_token(
        str(reg["access_token"]),
        secret_key=app.state.settings.jwt_secret_key,
    )

    rotated = await client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert rotated.status_code == 200
    new_refresh = rotated.json()["refresh_token"]

    grace_retry = await client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert grace_retry.status_code == 409
    assert grace_retry.json() == {
        "error": {
            "code": "refresh_in_progress",
            "message": "Session refresh already in progress. Please retry.",
            "field_errors": {},
        }
    }

    async with app.state.session_factory() as session:
        row = (
            await session.execute(
                select(DeviceSessionModel).where(DeviceSessionModel.id == claims.session_id)
            )
        ).scalar_one()
        assert row.revoked_at is None
        assert row.revocation_reason is None

    still_works = await client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
    assert still_works.status_code == 200


async def test_refresh_previous_token_outside_15s_revokes_session_with_token_reuse(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    reg = await _register_user(client, fake_email_sender)
    old_refresh = str(reg["refresh_token"])
    claims = decode_access_token(
        str(reg["access_token"]),
        secret_key=app.state.settings.jwt_secret_key,
    )

    rotated = await client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert rotated.status_code == 200
    new_refresh = rotated.json()["refresh_token"]

    async with app.state.session_factory() as session:
        await session.execute(
            update(DeviceSessionModel)
            .where(DeviceSessionModel.id == claims.session_id)
            .values(
                created_at=datetime.now(UTC) - timedelta(seconds=30),
                last_rotated_at=datetime.now(UTC) - timedelta(seconds=16),
            )
        )
        await session.commit()

    reuse = await client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert reuse.status_code == 401
    assert reuse.json() == {
        "error": {
            "code": "session_invalid",
            "message": "Your session has ended. Please sign in again.",
            "field_errors": {},
        }
    }

    async with app.state.session_factory() as session:
        row = (
            await session.execute(
                select(DeviceSessionModel).where(DeviceSessionModel.id == claims.session_id)
            )
        ).scalar_one()
        assert row.revoked_at is not None
        assert row.revocation_reason == "token_reuse"

    after_revocation = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": new_refresh}
    )
    assert after_revocation.status_code == 401
    assert after_revocation.json()["error"]["code"] == "session_invalid"


async def test_refresh_expired_idle_session_and_blank_token(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    reg = await _register_user(client, fake_email_sender)
    refresh_token = str(reg["refresh_token"])
    claims = decode_access_token(
        str(reg["access_token"]),
        secret_key=app.state.settings.jwt_secret_key,
    )

    blank = await client.post("/api/v1/auth/refresh", json={"refresh_token": "   "})
    assert blank.status_code == 422
    assert blank.json()["error"]["code"] == "validation_error"

    unknown = await client.post("/api/v1/auth/refresh", json={"refresh_token": "unknown-token"})
    assert unknown.status_code == 401
    assert unknown.json()["error"]["code"] == "session_invalid"

    async with app.state.session_factory() as session:
        await session.execute(
            update(DeviceSessionModel)
            .where(DeviceSessionModel.id == UUID(str(claims.session_id)))
            .values(
                created_at=datetime.now(UTC) - timedelta(days=30),
                last_activity_at=datetime.now(UTC) - timedelta(days=30),
                expires_at=datetime.now(UTC),
            )
        )
        await session.commit()

    expired = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert expired.status_code == 401
    assert expired.json()["error"]["code"] == "session_invalid"
