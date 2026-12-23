from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
from fastapi import FastAPI
from sqlalchemy import select

from app.modules.accounts.domain.errors import EmailDeliveryError
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender
from app.modules.accounts.infrastructure.models import DeviceSessionModel, UserModel
from app.modules.accounts.infrastructure.security import (
    decode_access_token,
    hash_token,
    verify_password,
)


def _valid_payload(
    *,
    display_name: str = "  Alex  Rivera  ",
    username: str = "Alex_Rivera",
    email: str = "Alex@Example.com",
    password: str = " Strong!Pass1 ",
) -> dict[str, str]:
    return {
        "display_name": display_name,
        "username": username,
        "email": email,
        "password": password,
    }


async def test_register_success_persists_user_session_and_sends_only_welcome_email(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    before = datetime.now(UTC)
    response = await client.post("/api/v1/auth/register", json=_valid_payload())
    after = datetime.now(UTC)

    assert response.status_code == 201
    assert response.headers.get("cache-control") == "no-store"
    assert response.headers.get("pragma") == "no-cache"

    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 900
    assert isinstance(body["access_token"], str) and body["access_token"]
    assert isinstance(body["refresh_token"], str) and body["refresh_token"]

    user_dto = body["user"]
    assert user_dto["display_name"] == "Alex  Rivera"
    assert user_dto["username"] == "Alex_Rivera"
    assert user_dto["email"] == "Alex@Example.com"
    assert "password" not in user_dto
    assert "password_hash" not in user_dto

    claims = decode_access_token(
        body["access_token"],
        secret_key=app.state.settings.jwt_secret_key,
    )
    assert claims.user_id == UUID(user_dto["id"])

    async with app.state.session_factory() as session:
        user_row = (
            await session.execute(select(UserModel).where(UserModel.id == claims.user_id))
        ).scalar_one()
        assert user_row.display_name == "Alex  Rivera"
        assert user_row.username == "Alex_Rivera"
        assert user_row.username_normalized == "alex_rivera"
        assert user_row.email == "Alex@Example.com"
        assert user_row.email_normalized == "alex@example.com"
        assert user_row.password_hash != " Strong!Pass1 "
        assert await verify_password(" Strong!Pass1 ", user_row.password_hash) is True
        assert await verify_password("Strong!Pass1", user_row.password_hash) is False

        session_row = (
            await session.execute(
                select(DeviceSessionModel).where(DeviceSessionModel.id == claims.session_id)
            )
        ).scalar_one()
        assert session_row.user_id == user_row.id
        assert session_row.refresh_token_hash == hash_token(body["refresh_token"])
        assert session_row.refresh_token_hash != body["refresh_token"]
        assert session_row.revoked_at is None
        assert session_row.revocation_reason is None
        expected_min = before + timedelta(days=30) - timedelta(seconds=2)
        expected_max = after + timedelta(days=30) + timedelta(seconds=2)
        assert expected_min <= session_row.expires_at <= expected_max

    assert len(fake_email_sender.outbox) == 1
    sent = fake_email_sender.outbox[0]
    assert sent.email_type == "welcome"
    assert sent.to_email == "Alex@Example.com"
    assert "@Alex_Rivera" in sent.text_content
    assert all(msg.email_type != "sign_in_alert" for msg in fake_email_sender.outbox)


async def test_register_duplicate_username_case_insensitive_returns_409(
    client: httpx.AsyncClient,
) -> None:
    first = await client.post("/api/v1/auth/register", json=_valid_payload())
    assert first.status_code == 201

    second = await client.post(
        "/api/v1/auth/register",
        json=_valid_payload(username="alex_rivera", email="other@example.com"),
    )
    assert second.status_code == 409
    err = second.json()["error"]
    assert err["code"] == "username_taken"
    assert err["field_errors"] == {"username": ["This username is already taken."]}


async def test_register_duplicate_email_case_insensitive_returns_409(
    client: httpx.AsyncClient,
) -> None:
    first = await client.post("/api/v1/auth/register", json=_valid_payload())
    assert first.status_code == 201

    second = await client.post(
        "/api/v1/auth/register",
        json=_valid_payload(username="another_user", email="ALEX@example.com"),
    )
    assert second.status_code == 409
    err = second.json()["error"]
    assert err["code"] == "email_taken"
    assert err["field_errors"] == {"email": ["This email address is already registered."]}


async def test_register_dual_collision_returns_account_conflict_with_both_field_errors(
    client: httpx.AsyncClient,
) -> None:
    first = await client.post("/api/v1/auth/register", json=_valid_payload())
    assert first.status_code == 201

    second = await client.post(
        "/api/v1/auth/register",
        json=_valid_payload(username="alex_rivera", email="alex@example.com"),
    )
    assert second.status_code == 409
    err = second.json()["error"]
    assert err["code"] == "account_conflict"
    assert err["field_errors"] == {
        "username": ["This username is already taken."],
        "email": ["This email address is already registered."],
    }


async def test_register_concurrent_identical_normalized_yields_one_201_and_one_409(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    resp_a, resp_b = await asyncio.gather(
        client.post(
            "/api/v1/auth/register",
            json=_valid_payload(username="alex_rivera", email="alex@example.com"),
        ),
        client.post(
            "/api/v1/auth/register",
            json=_valid_payload(username="Alex_Rivera", email="Alex@Example.com"),
        ),
    )

    statuses = sorted([resp_a.status_code, resp_b.status_code])
    assert statuses == [201, 409]

    conflict_resp = resp_a if resp_a.status_code == 409 else resp_b
    assert conflict_resp.json()["error"]["code"] in {
        "username_taken",
        "email_taken",
        "account_conflict",
    }

    async with app.state.session_factory() as session:
        users = (await session.execute(select(UserModel))).scalars().all()
        sessions = (await session.execute(select(DeviceSessionModel))).scalars().all()
        assert len(users) == 1
        assert len(sessions) == 1


async def test_register_reserved_username_and_multi_field_invalid_return_422_with_all_errors(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Alex\nRivera",
            "username": "Admin",
            "email": "not-an-email",
            "password": "short ",
        },
    )
    assert response.status_code == 422
    err = response.json()["error"]
    assert err["code"] == "validation_error"
    field_errors = err["field_errors"]
    assert set(field_errors.keys()) == {"display_name", "username", "email", "password"}
    assert field_errors["username"] == ["This username is reserved and cannot be used."]
    assert len(field_errors["password"]) >= 3

    async with app.state.session_factory() as session:
        users = (await session.execute(select(UserModel))).scalars().all()
        assert users == []


async def test_register_rate_limit_returns_neutral_429_with_retry_after(
    client: httpx.AsyncClient,
) -> None:
    for idx in range(5):
        resp = await client.post(
            "/api/v1/auth/register",
            json=_valid_payload(username=f"user_{idx}", email=f"user{idx}@example.com"),
        )
        assert resp.status_code == 201

    throttled = await client.post(
        "/api/v1/auth/register",
        json=_valid_payload(username="user_5", email="user5@example.com"),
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


async def test_register_succeeds_when_welcome_email_fails_or_is_slow(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    fake_email_sender.fail_with = EmailDeliveryError(
        "Brevo unavailable", status_code=503, retryable=True
    )
    failed_email_resp = await client.post(
        "/api/v1/auth/register",
        json=_valid_payload(username="resilient_one", email="one@example.com"),
    )
    assert failed_email_resp.status_code == 201
    assert fake_email_sender.outbox == []

    fake_email_sender.clear()
    fake_email_sender.delay_seconds = 0.25
    slow_email_resp = await client.post(
        "/api/v1/auth/register",
        json=_valid_payload(username="resilient_two", email="two@example.com"),
    )
    assert slow_email_resp.status_code == 201
    assert len(fake_email_sender.outbox) == 1
    assert fake_email_sender.outbox[0].email_type == "welcome"

    async with app.state.session_factory() as session:
        users = (await session.execute(select(UserModel))).scalars().all()
        assert len(users) == 2
