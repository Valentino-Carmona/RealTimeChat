from __future__ import annotations

from typing import cast
from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.rate_limit import InMemoryRateLimiter, RateLimitRule
from app.modules.accounts.api.schemas import LoginRequest, RegisterRequest
from app.modules.accounts.application.service import (
    AccountsService,
    _translate_unique_violation,
)
from app.modules.accounts.domain.errors import (
    AccountValidationError,
    EmailTakenError,
    RateLimitedError,
    UsernameTakenError,
)


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        APP_ENV="test",
        EMAIL_PROVIDER="stub",
        JWT_SECRET_KEY="unit-service-jwt-secret-at-least-32-chars",
    )


def _make_integrity_error(pgcode: str, constraint_name: str, detail: str) -> IntegrityError:
    err_cls = type(
        "PgErr",
        (Exception,),
        {"pgcode": pgcode, "constraint_name": constraint_name},
    )
    return IntegrityError(
        statement="INSERT INTO users ...",
        params={},
        orig=cast(BaseException, err_cls(detail)),
    )


def test_translate_unique_violation_maps_username_email_and_ignores_others() -> None:
    user_err = _translate_unique_violation(
        _make_integrity_error("23505", "uq_users_username_normalized", "duplicate key")
    )
    assert isinstance(user_err, UsernameTakenError)

    email_err = _translate_unique_violation(
        _make_integrity_error("23505", "uq_users_email_normalized", "duplicate key")
    )
    assert isinstance(email_err, EmailTakenError)

    other_err = _translate_unique_violation(
        _make_integrity_error("23514", "ck_users_email_len", "check violation")
    )
    assert other_err is None

    unrelated_unique = _translate_unique_violation(
        _make_integrity_error("23505", "uq_other_table", "unique constraint")
    )
    assert unrelated_unique is None


async def test_register_rejects_invalid_fields_and_non_ascii_email() -> None:
    svc = AccountsService(
        session=cast(AsyncSession, MagicMock()),
        settings=_settings(),
        rate_limiter=InMemoryRateLimiter(),
    )
    with pytest.raises(AccountValidationError) as exc_info:
        await svc.register(
            RegisterRequest(
                display_name="   ",
                username="admin",
                email="\u0130@example.com",
                password="weak",
            ),
            client_ip="127.0.0.1",
        )
    assert set(exc_info.value.field_errors.keys()) == {
        "display_name",
        "username",
        "email",
        "password",
    }


async def test_register_enforces_rate_limit() -> None:
    limiter = InMemoryRateLimiter()
    rule = RateLimitRule(max_attempts=1, window_seconds=60)
    limiter.check("register:ip:10.0.0.1", rule)
    svc = AccountsService(
        session=cast(AsyncSession, MagicMock()),
        settings=_settings(),
        rate_limiter=limiter,
    )
    with pytest.raises(RateLimitedError):
        for _ in range(15):
            try:
                await svc.register(
                    RegisterRequest(
                        display_name="   ",
                        username="ab",
                        email="bad",
                        password="bad",
                    ),
                    client_ip="10.0.0.1",
                )
            except AccountValidationError:
                continue


async def test_login_rejects_blank_fields_before_touching_db() -> None:
    svc = AccountsService(
        session=cast(AsyncSession, MagicMock()),
        settings=_settings(),
        rate_limiter=InMemoryRateLimiter(),
    )
    with pytest.raises(AccountValidationError) as exc_info:
        await svc.login(LoginRequest(identifier="   ", password=""), client_ip="127.0.0.1")
    assert "identifier" in exc_info.value.field_errors
    assert "password" in exc_info.value.field_errors
