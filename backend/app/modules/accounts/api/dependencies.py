from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Annotated, cast

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.rate_limit import RateLimiter
from app.modules.accounts.domain.entities import DeviceSession, UserAccount
from app.modules.accounts.domain.errors import SessionInvalidError
from app.modules.accounts.domain.ports import EmailSender

_bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_rate_limiter(request: Request) -> RateLimiter:
    return cast(RateLimiter, request.app.state.rate_limiter)


def get_email_sender(request: Request) -> EmailSender:
    return cast(EmailSender, request.app.state.email_sender)


def get_db_engine(request: Request) -> AsyncEngine:
    return cast(AsyncEngine, request.app.state.db_engine)


async def get_db_session(request: Request) -> AsyncGenerator[AsyncSession]:
    session_factory = cast(
        async_sessionmaker[AsyncSession],
        request.app.state.session_factory,
    )
    async with session_factory() as session:
        yield session


async def get_current_session(
    _credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
) -> DeviceSession:
    """Fail-closed auth dependency seam; active-session DB check lands in T041."""
    raise SessionInvalidError()


async def get_current_user(
    _session: Annotated[DeviceSession, Depends(get_current_session)],
) -> UserAccount:
    """Fail-closed user dependency seam; active-session lookup lands in T041."""
    raise SessionInvalidError()
