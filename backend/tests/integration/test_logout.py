from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
from fastapi import FastAPI
from sqlalchemy import select, update

from app.modules.accounts.infrastructure.fake_email import FakeEmailSender
from app.modules.accounts.infrastructure.models import DeviceSessionModel
from app.modules.accounts.infrastructure.security import create_access_token, decode_access_token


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


async def test_users_me_returns_profile_for_active_session_with_no_store_headers(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    session_a = await _register_user(client, fake_email_sender)
    access_a = str(session_a["access_token"])

    resp = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {access_a}"},
    )
    assert resp.status_code == 200
    assert resp.headers.get("cache-control") == "no-store"
    assert resp.headers.get("pragma") == "no-cache"

    body = resp.json()
    assert body == session_a["user"]
    assert body["username"] == "Alex_Rivera"
    assert body["email"] == "Alex@Example.com"
    assert "password_hash" not in body


async def test_users_me_rejects_missing_invalid_expired_revoked_and_idle_sessions(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    expected_error = {
        "error": {
            "code": "session_invalid",
            "message": "Your session has ended. Please sign in again.",
            "field_errors": {},
        }
    }

    missing = await client.get("/api/v1/users/me")
    assert missing.status_code == 401
    assert missing.json() == expected_error

    malformed = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": "Bearer not-a-jwt"},
    )
    assert malformed.status_code == 401
    assert malformed.json() == expected_error

    reg = await _register_user(client, fake_email_sender)
    access_token = str(reg["access_token"])
    claims = decode_access_token(
        access_token,
        secret_key=app.state.settings.jwt_secret_key,
    )

    expired_jwt = create_access_token(
        user_id=claims.user_id,
        session_id=claims.session_id,
        secret_key=app.state.settings.jwt_secret_key,
        ttl_seconds=60,
        now_utc=datetime.now(UTC) - timedelta(minutes=5),
    )
    expired_jwt_resp = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {expired_jwt}"},
    )
    assert expired_jwt_resp.status_code == 401
    assert expired_jwt_resp.json() == expected_error

    wrong_sub_jwt = create_access_token(
        user_id=uuid4(),
        session_id=claims.session_id,
        secret_key=app.state.settings.jwt_secret_key,
    )
    wrong_sub_resp = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {wrong_sub_jwt}"},
    )
    assert wrong_sub_resp.status_code == 401
    assert wrong_sub_resp.json() == expected_error

    async with app.state.session_factory() as session:
        await session.execute(
            update(DeviceSessionModel)
            .where(DeviceSessionModel.id == claims.session_id)
            .values(
                created_at=datetime.now(UTC) - timedelta(days=30),
                last_activity_at=datetime.now(UTC) - timedelta(days=30),
                expires_at=datetime.now(UTC),
            )
        )
        await session.commit()

    idle_resp = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert idle_resp.status_code == 401
    assert idle_resp.json() == expected_error


async def test_logout_revokes_only_device_a_immediately_and_preserves_device_b_and_profile(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    device_a = await _register_user(client, fake_email_sender)
    device_b = await _login_user(client, fake_email_sender)

    access_a = str(device_a["access_token"])
    refresh_a = str(device_a["refresh_token"])
    access_b = str(device_b["access_token"])
    refresh_b = str(device_b["refresh_token"])

    claims_a = decode_access_token(access_a, secret_key=app.state.settings.jwt_secret_key)
    claims_b = decode_access_token(access_b, secret_key=app.state.settings.jwt_secret_key)

    logout_resp = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {access_a}"},
        json={"refresh_token": refresh_a},
    )
    assert logout_resp.status_code == 204
    assert logout_resp.headers.get("cache-control") == "no-store"
    assert logout_resp.headers.get("pragma") == "no-cache"

    # Device A's unexpired Access JWT is immediately rejected.
    me_a = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {access_a}"},
    )
    assert me_a.status_code == 401
    assert me_a.json()["error"]["code"] == "session_invalid"

    refresh_a_resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_a})
    assert refresh_a_resp.status_code == 401
    assert refresh_a_resp.json()["error"]["code"] == "session_invalid"

    # Device B remains active and usable.
    me_b = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {access_b}"},
    )
    assert me_b.status_code == 200
    assert me_b.json() == device_a["user"]

    refresh_b_resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_b})
    assert refresh_b_resp.status_code == 200

    async with app.state.session_factory() as session:
        row_a = (
            await session.execute(
                select(DeviceSessionModel).where(DeviceSessionModel.id == claims_a.session_id)
            )
        ).scalar_one()
        row_b = (
            await session.execute(
                select(DeviceSessionModel).where(DeviceSessionModel.id == claims_b.session_id)
            )
        ).scalar_one()
        assert row_a.revoked_at is not None
        assert row_a.revocation_reason == "logout"
        assert row_b.revoked_at is None
        assert row_b.revocation_reason is None

    # Re-login preserves saved profile intact.
    relogin = await _login_user(client, fake_email_sender)
    assert relogin["user"] == device_a["user"]


async def test_logout_with_expired_or_missing_bearer_falls_back_to_refresh_token(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    device_a = await _register_user(client, fake_email_sender)
    device_b = await _login_user(client, fake_email_sender)

    access_a = str(device_a["access_token"])
    refresh_a = str(device_a["refresh_token"])
    access_b = str(device_b["access_token"])
    refresh_b = str(device_b["refresh_token"])

    claims_a = decode_access_token(access_a, secret_key=app.state.settings.jwt_secret_key)
    expired_jwt_a = create_access_token(
        user_id=claims_a.user_id,
        session_id=claims_a.session_id,
        secret_key=app.state.settings.jwt_secret_key,
        ttl_seconds=60,
        now_utc=datetime.now(UTC) - timedelta(minutes=10),
    )

    resp_expired = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {expired_jwt_a}"},
        json={"refresh_token": refresh_a},
    )
    assert resp_expired.status_code == 204

    check_a = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {access_a}"},
    )
    assert check_a.status_code == 401

    # Missing Bearer header falls back to refresh_token body for Device B.
    resp_missing = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": refresh_b},
    )
    assert resp_missing.status_code == 204

    check_b = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {access_b}"},
    )
    assert check_b.status_code == 401


async def test_logout_mismatched_valid_bearer_and_other_refresh_revokes_only_bearer_sid(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    device_a = await _register_user(client, fake_email_sender)
    device_b = await _login_user(client, fake_email_sender)

    access_a = str(device_a["access_token"])
    access_b = str(device_b["access_token"])
    refresh_b = str(device_b["refresh_token"])

    claims_a = decode_access_token(access_a, secret_key=app.state.settings.jwt_secret_key)
    claims_b = decode_access_token(access_b, secret_key=app.state.settings.jwt_secret_key)

    resp = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {access_a}"},
        json={"refresh_token": refresh_b},
    )
    assert resp.status_code == 204

    async with app.state.session_factory() as session:
        row_a = (
            await session.execute(
                select(DeviceSessionModel).where(DeviceSessionModel.id == claims_a.session_id)
            )
        ).scalar_one()
        row_b = (
            await session.execute(
                select(DeviceSessionModel).where(DeviceSessionModel.id == claims_b.session_id)
            )
        ).scalar_one()
        assert row_a.revoked_at is not None
        assert row_a.revocation_reason == "logout"
        assert row_b.revoked_at is None

    # Repeat with already-revoked valid Bearer JWT for A + active refresh token for B:
    # must NOT fall back to revoking Device B.
    repeat_resp = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {access_a}"},
        json={"refresh_token": refresh_b},
    )
    assert repeat_resp.status_code == 204

    me_b = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {access_b}"},
    )
    assert me_b.status_code == 200


async def test_logout_is_idempotent_for_missing_unknown_revoked_and_expired_credentials(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    empty_resp = await client.post("/api/v1/auth/logout")
    assert empty_resp.status_code == 204

    unknown_resp = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": "Bearer garbage-token"},
        json={"refresh_token": "unknown-refresh-token"},
    )
    assert unknown_resp.status_code == 204

    malformed_scheme = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": "Basic dXNlcjpwYXNz"},
        json={"refresh_token": "unknown-refresh-token"},
    )
    assert malformed_scheme.status_code == 204

    reg = await _register_user(client, fake_email_sender)
    access = str(reg["access_token"])
    refresh = str(reg["refresh_token"])
    claims = decode_access_token(access, secret_key=app.state.settings.jwt_secret_key)

    first = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {access}"},
        json={"refresh_token": refresh},
    )
    assert first.status_code == 204

    second = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {access}"},
        json={"refresh_token": refresh},
    )
    assert second.status_code == 204

    # Expired session returns 204 without overwriting revoked_at.
    reg_exp = await _login_user(client, fake_email_sender)
    claims_exp = decode_access_token(
        str(reg_exp["access_token"]), secret_key=app.state.settings.jwt_secret_key
    )
    async with app.state.session_factory() as session:
        await session.execute(
            update(DeviceSessionModel)
            .where(DeviceSessionModel.id == claims_exp.session_id)
            .values(
                created_at=datetime.now(UTC) - timedelta(days=30),
                last_activity_at=datetime.now(UTC) - timedelta(days=30),
                expires_at=datetime.now(UTC),
            )
        )
        await session.commit()

    exp_logout = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": str(reg_exp["refresh_token"])},
    )
    assert exp_logout.status_code == 204

    async with app.state.session_factory() as session:
        row_a = (
            await session.execute(
                select(DeviceSessionModel).where(DeviceSessionModel.id == claims.session_id)
            )
        ).scalar_one()
        row_exp = (
            await session.execute(
                select(DeviceSessionModel).where(DeviceSessionModel.id == claims_exp.session_id)
            )
        ).scalar_one()
        assert row_a.revocation_reason == "logout"
        assert row_exp.revoked_at is None
        assert row_exp.revocation_reason is None
