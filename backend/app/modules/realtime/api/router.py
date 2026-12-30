from __future__ import annotations

import json
import logging
import time
from collections import deque
from datetime import UTC, datetime
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.dependencies import (
    get_realtime_broker,
    get_realtime_lifecycle_handler,
    get_ws_ticket_store,
)
from app.core.errors import RateLimitedError
from app.core.rate_limit import (
    TYPING_SIGNAL_USER_RULE,
    WS_TICKET_USER_RULE,
    RateLimiter,
)
from app.modules.accounts.api.dependencies import (
    get_current_session,
    get_current_user,
    get_rate_limiter,
)
from app.modules.accounts.domain.entities import DeviceSession, UserAccount
from app.modules.accounts.infrastructure.repository import AccountsRepository
from app.modules.realtime.domain.events import (
    EVENT_PROTOCOL_VERSION,
    ConnectedPayload,
    PongPayload,
    build_event_envelope,
)
from app.modules.realtime.domain.ports import (
    ConnectionLimitExceededError,
    RealtimeBroker,
)
from app.modules.realtime.infrastructure.ticket_store import InMemoryWsTicketStore

logger = logging.getLogger(__name__)

WS_TICKET_EXPIRES_IN_SECONDS = 30
WS_CLOSE_UNAUTHORIZED = 4401
WS_CLOSE_ORIGIN_NOT_ALLOWED = 4403
WS_CLOSE_POLICY_VIOLATION = 1008
WS_CLOSE_MESSAGE_TOO_BIG = 1009
MAX_CLIENT_FRAME_BYTES = 4096
MAX_CLIENT_FRAMES_PER_WINDOW = 40
CLIENT_FRAME_WINDOW_SECONDS = 10.0

realtime_router = APIRouter(prefix="/api/v1", tags=["realtime"])


class WsTicketResponse(BaseModel):
    ticket: str
    expires_in: int


def _normalize_origin(origin: str) -> str:
    return origin.strip().rstrip("/")


def _is_origin_allowed(origin: str | None, settings: Settings) -> bool:
    allowed = {_normalize_origin(item) for item in settings.cors_origins_list}
    if origin is None or not origin.strip():
        return settings.app_env not in {"staging", "production"}
    return _normalize_origin(origin) in allowed


@realtime_router.post(
    "/auth/ws-ticket",
    response_model=WsTicketResponse,
    status_code=status.HTTP_200_OK,
)
async def issue_ws_ticket(
    current_session: Annotated[DeviceSession, Depends(get_current_session)],
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    ticket_store: Annotated[InMemoryWsTicketStore, Depends(get_ws_ticket_store)],
) -> WsTicketResponse:
    decision = rate_limiter.check(
        f"ws_ticket:user:{current_user.id}",
        WS_TICKET_USER_RULE,
    )
    if not decision.allowed:
        raise RateLimitedError(decision.retry_after_seconds)

    raw_ticket = ticket_store.issue(
        user_id=current_user.id,
        session_id=current_session.id,
        session_expires_at=current_session.expires_at,
    )
    return WsTicketResponse(ticket=raw_ticket, expires_in=WS_TICKET_EXPIRES_IN_SECONDS)


@realtime_router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    ticket: Annotated[str, Query()] = "",
) -> None:
    settings = cast(Settings, websocket.app.state.settings)
    origin = websocket.headers.get("origin")
    if not _is_origin_allowed(origin, settings):
        await websocket.close(code=WS_CLOSE_ORIGIN_NOT_ALLOWED, reason="Origin not allowed")
        return

    ticket_store = get_ws_ticket_store(websocket)
    record = ticket_store.consume(ticket)
    if record is None:
        await websocket.close(code=WS_CLOSE_UNAUTHORIZED, reason="Invalid or expired ticket")
        return

    session_factory = cast(
        async_sessionmaker[AsyncSession],
        websocket.app.state.session_factory,
    )
    now_utc = datetime.now(UTC)
    session_expires_at: datetime | None = None
    async with session_factory() as db_session:
        repo = AccountsRepository(db_session)
        device_session = await repo.get_device_session_by_id(record.session_id)
        if (
            device_session is not None
            and device_session.user_id == record.user_id
            and device_session.status_at(now_utc) == "active"
        ):
            session_expires_at = device_session.expires_at

    if session_expires_at is None:
        await websocket.close(code=WS_CLOSE_UNAUTHORIZED, reason="Invalid or expired session")
        return

    broker: RealtimeBroker = get_realtime_broker(websocket)
    if not broker.can_accept_connection(user_id=record.user_id, session_id=record.session_id):
        await websocket.close(
            code=WS_CLOSE_POLICY_VIOLATION,
            reason="Connection limit exceeded",
        )
        return

    await websocket.accept()
    connected_event = build_event_envelope(
        "connected",
        ConnectedPayload(server_time=datetime.now(UTC)),
    )
    try:
        # Send handshake before registering so no broker event can precede `connected`.
        await websocket.send_json(connected_event.to_dict())
    except WebSocketDisconnect:
        return
    except Exception:
        logger.debug(
            "WebSocket failed while sending connected handshake",
            extra={"event": "ws_connected_send_error"},
        )
        return

    was_online = broker.is_user_online(record.user_id)
    try:
        connection_id = await broker.register_connection(
            websocket=websocket,
            user_id=record.user_id,
            session_id=record.session_id,
            session_expires_at=session_expires_at,
        )
    except ConnectionLimitExceededError:
        await websocket.close(
            code=WS_CLOSE_POLICY_VIOLATION,
            reason="Connection limit exceeded",
        )
        return

    lifecycle_handler = get_realtime_lifecycle_handler(websocket)
    frame_timestamps: deque[float] = deque()
    try:
        # Run delivery catch-up and online lifecycle only after handshake and registration
        # so any failure pairs cleanly with `finally: unregister_connection`.
        await lifecycle_handler.on_user_connected(
            user_id=record.user_id,
            became_online=not was_online,
        )
        while True:
            raw_text = await websocket.receive_text()
            if len(raw_text.encode("utf-8")) > MAX_CLIENT_FRAME_BYTES:
                await broker.close_connection(
                    connection_id,
                    code=WS_CLOSE_MESSAGE_TOO_BIG,
                    reason="Message too large",
                )
                break
            now_mono = time.monotonic()
            cutoff = now_mono - CLIENT_FRAME_WINDOW_SECONDS
            while frame_timestamps and frame_timestamps[0] <= cutoff:
                frame_timestamps.popleft()
            if len(frame_timestamps) >= MAX_CLIENT_FRAMES_PER_WINDOW:
                await broker.close_connection(
                    connection_id,
                    code=WS_CLOSE_POLICY_VIOLATION,
                    reason="Frame rate limit exceeded",
                )
                break
            frame_timestamps.append(now_mono)
            try:
                frame = json.loads(raw_text)
            except ValueError:
                continue
            if not isinstance(frame, dict) or frame.get("v") != EVENT_PROTOCOL_VERSION:
                continue
            frame_type = frame.get("type")
            if frame_type == "ping":
                pong_event = build_event_envelope("pong", PongPayload())
                await broker.send_to_connection(connection_id, pong_event.to_dict())
            elif frame_type in {"typing_start", "typing_stop"}:
                payload = frame.get("payload")
                if not isinstance(payload, dict):
                    continue
                raw_conv_id = payload.get("conversation_id")
                if not isinstance(raw_conv_id, str):
                    continue
                try:
                    conv_id = UUID(raw_conv_id)
                except ValueError:
                    continue
                rate_limiter = cast(RateLimiter, websocket.app.state.rate_limiter)
                decision = rate_limiter.check(
                    f"typing:user:{record.user_id}",
                    TYPING_SIGNAL_USER_RULE,
                )
                if not decision.allowed:
                    continue
                await lifecycle_handler.on_typing_signal(
                    user_id=record.user_id,
                    conversation_id=conv_id,
                    is_typing=frame_type == "typing_start",
                )
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.debug(
            "WebSocket connection loop terminated unexpectedly",
            extra={"event": "ws_loop_error", "connection_id": str(connection_id)},
        )
    finally:
        await broker.unregister_connection(connection_id)
