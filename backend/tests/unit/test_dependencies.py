from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import cast
from uuid import UUID, uuid4

import pytest
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.accounts.api import dependencies as deps
from app.modules.accounts.domain.entities import DeviceSession, UserAccount
from app.modules.accounts.domain.errors import SessionInvalidError
from app.modules.accounts.infrastructure.security import create_access_token

_SECRET = "unit-deps-jwt-secret-at-least-32-chars"


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        APP_ENV="test",
        EMAIL_PROVIDER="stub",
        JWT_SECRET_KEY=_SECRET,
    )


def _device_session(
    *,
    user_id: object,
    session_id: object,
    revoked_at: datetime | None = None,
    expires_offset: timedelta = timedelta(days=30),
) -> DeviceSession:
    now = datetime.now(UTC)
    return DeviceSession(
        id=cast(UUID, session_id),
        user_id=cast(UUID, user_id),
        refresh_token_hash="a" * 64,
        previous_refresh_token_hash=None,
        last_rotated_at=None,
        created_at=now,
        last_activity_at=now,
        expires_at=now + expires_offset,
        revoked_at=revoked_at,
        revocation_reason="logout" if revoked_at else None,
    )


async def test_get_current_session_rejects_missing_and_non_bearer_credentials() -> None:
    session = cast(AsyncSession, SimpleNamespace())
    settings = _settings()

    with pytest.raises(SessionInvalidError):
        await deps.get_current_session(None, session, settings)

    basic = HTTPAuthorizationCredentials(scheme="Basic", credentials="abc")
    with pytest.raises(SessionInvalidError):
        await deps.get_current_session(basic, session, settings)

    empty = HTTPAuthorizationCredentials(scheme="Bearer", credentials="")
    with pytest.raises(SessionInvalidError):
        await deps.get_current_session(empty, session, settings)


async def test_get_current_session_rejects_invalid_jwt() -> None:
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="not-a-jwt")
    with pytest.raises(SessionInvalidError):
        await deps.get_current_session(creds, cast(AsyncSession, SimpleNamespace()), _settings())


async def test_get_current_session_rejects_missing_revoked_expired_or_wrong_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid4()
    session_id = uuid4()
    token = create_access_token(user_id=user_id, session_id=session_id, secret_key=_SECRET)
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    dummy_session = cast(AsyncSession, SimpleNamespace())

    class _FakeRepo:
        def __init__(self, _s: AsyncSession) -> None:
            pass

        result: DeviceSession | None = None

        async def get_device_session_by_id(self, _id: UUID) -> DeviceSession | None:
            return self.result

    monkeypatch.setattr(deps, "AccountsRepository", _FakeRepo)

    for candidate in (
        None,
        _device_session(user_id=uuid4(), session_id=session_id),
        _device_session(user_id=user_id, session_id=session_id, revoked_at=datetime.now(UTC)),
        _device_session(
            user_id=user_id,
            session_id=session_id,
            expires_offset=timedelta(seconds=-5),
        ),
    ):
        _FakeRepo.result = candidate
        with pytest.raises(SessionInvalidError):
            await deps.get_current_session(creds, dummy_session, _settings())

    valid = _device_session(user_id=user_id, session_id=session_id)
    _FakeRepo.result = valid
    resolved = await deps.get_current_session(creds, dummy_session, _settings())
    assert resolved == valid


async def test_get_current_user_handles_missing_and_valid_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid4()
    session_id = uuid4()
    active_session = _device_session(user_id=user_id, session_id=session_id)
    now = datetime.now(UTC)
    expected_user = UserAccount(
        id=user_id,
        display_name="Unit User",
        username="unit_user",
        username_normalized="unit_user",
        email="unit@example.com",
        email_normalized="unit@example.com",
        password_hash="hashed",
        created_at=now,
        updated_at=now,
    )

    class _FakeRepo:
        result: UserAccount | None = None

        def __init__(self, _s: AsyncSession) -> None:
            pass

        async def get_user_by_id(self, _uid: UUID) -> UserAccount | None:
            return self.result

    monkeypatch.setattr(deps, "AccountsRepository", _FakeRepo)

    with pytest.raises(SessionInvalidError):
        await deps.get_current_user(active_session, cast(AsyncSession, SimpleNamespace()))

    _FakeRepo.result = expected_user
    user = await deps.get_current_user(active_session, cast(AsyncSession, SimpleNamespace()))
    assert user == expected_user
