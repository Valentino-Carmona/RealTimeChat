from __future__ import annotations

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Annotated, cast

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from starlette.requests import HTTPConnection

from app.core.config import Settings
from app.core.rate_limit import RateLimiter
from app.modules.accounts.domain.entities import DeviceSession, UserAccount
from app.modules.accounts.domain.errors import SessionInvalidError
from app.modules.accounts.domain.ports import EmailSender, SessionDisconnector
from app.modules.accounts.infrastructure.repository import AccountsRepository
from app.modules.accounts.infrastructure.security import decode_access_token

if TYPE_CHECKING:
    from app.modules.blocking.domain.ports import BlockPresenceNotifier
    from app.modules.conversations.domain.ports import ConversationReceiptHook
    from app.modules.realtime.domain.ports import RealtimeBroker, RealtimeLifecycleHandler
    from app.modules.realtime.infrastructure.ticket_store import InMemoryWsTicketStore

_bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_rate_limiter(request: Request) -> RateLimiter:
    return cast(RateLimiter, request.app.state.rate_limiter)


def get_email_sender(request: Request) -> EmailSender:
    return cast(EmailSender, request.app.state.email_sender)


def get_session_disconnector(request: Request) -> SessionDisconnector:
    return cast(SessionDisconnector, request.app.state.realtime_broker)


def get_realtime_broker(connection: HTTPConnection) -> RealtimeBroker:
    return cast("RealtimeBroker", connection.app.state.realtime_broker)


def get_realtime_lifecycle_handler(connection: HTTPConnection) -> RealtimeLifecycleHandler:
    return cast("RealtimeLifecycleHandler", connection.app.state.realtime_lifecycle_handler)


def get_conversation_receipt_hook(request: Request) -> ConversationReceiptHook:
    return cast("ConversationReceiptHook", request.app.state.conversation_receipt_hook)


def get_block_presence_notifier(request: Request) -> BlockPresenceNotifier:
    return cast("BlockPresenceNotifier", request.app.state.block_presence_notifier)


def get_ws_ticket_store(connection: HTTPConnection) -> InMemoryWsTicketStore:
    return cast("InMemoryWsTicketStore", connection.app.state.ws_ticket_store)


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
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> DeviceSession:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise SessionInvalidError()

    now_utc = datetime.now(UTC)
    try:
        claims = decode_access_token(
            credentials.credentials,
            secret_key=settings.jwt_secret_key,
            now_utc=now_utc,
        )
    except ValueError as exc:
        raise SessionInvalidError() from exc

    repo = AccountsRepository(session)
    device_session = await repo.get_device_session_by_id(claims.session_id)
    if (
        device_session is None
        or device_session.user_id != claims.user_id
        or device_session.status_at(now_utc) != "active"
    ):
        raise SessionInvalidError()

    return device_session


async def get_current_user(
    current_session: Annotated[DeviceSession, Depends(get_current_session)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> UserAccount:
    repo = AccountsRepository(session)
    user = await repo.get_user_by_id(current_session.user_id)
    if user is None:
        raise SessionInvalidError()
    return user
