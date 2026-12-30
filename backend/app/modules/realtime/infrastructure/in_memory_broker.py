from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.modules.realtime.domain.ports import (
    ConnectionLimitExceededError,
    OfflineCallback,
    RealtimeConnection,
)

logger = logging.getLogger(__name__)

DEFAULT_SEND_TIMEOUT_SECONDS = 5.0
DEFAULT_MAX_CONNECTIONS_PER_USER = 10
DEFAULT_MAX_CONNECTIONS_PER_SESSION = 5
DEFAULT_MAX_GLOBAL_CONNECTIONS = 1000
WS_CLOSE_SESSION_INVALID = 4401


@dataclass(slots=True)
class ClientConnection:
    connection_id: UUID
    websocket: RealtimeConnection
    user_id: UUID
    session_id: UUID
    session_expires_at: datetime
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class InMemoryRealtimeBroker:
    def __init__(
        self,
        *,
        send_timeout_seconds: float = DEFAULT_SEND_TIMEOUT_SECONDS,
        max_connections_per_user: int = DEFAULT_MAX_CONNECTIONS_PER_USER,
        max_connections_per_session: int = DEFAULT_MAX_CONNECTIONS_PER_SESSION,
        max_global_connections: int = DEFAULT_MAX_GLOBAL_CONNECTIONS,
    ) -> None:
        self._send_timeout_seconds = send_timeout_seconds
        self._max_connections_per_user = max_connections_per_user
        self._max_connections_per_session = max_connections_per_session
        self._max_global_connections = max_global_connections
        self._by_id: dict[UUID, ClientConnection] = {}
        self._by_user: dict[UUID, set[UUID]] = {}
        self._by_session: dict[UUID, set[UUID]] = {}
        self._offline_callback: OfflineCallback | None = None

    def active_connection_count(self) -> int:
        return len(self._by_id)

    def is_user_online(self, user_id: UUID) -> bool:
        return bool(self._by_user.get(user_id))

    def set_offline_callback(self, callback: OfflineCallback | None) -> None:
        self._offline_callback = callback

    def can_accept_connection(self, *, user_id: UUID, session_id: UUID) -> bool:
        if len(self._by_id) >= self._max_global_connections:
            return False
        if len(self._by_user.get(user_id, ())) >= self._max_connections_per_user:
            return False
        return len(self._by_session.get(session_id, ())) < self._max_connections_per_session

    async def register_connection(
        self,
        *,
        websocket: RealtimeConnection,
        user_id: UUID,
        session_id: UUID,
        session_expires_at: datetime,
    ) -> UUID:
        if not self.can_accept_connection(user_id=user_id, session_id=session_id):
            raise ConnectionLimitExceededError("WebSocket connection limit exceeded")
        connection_id = uuid4()
        normalized_expiry = (
            session_expires_at.replace(tzinfo=UTC)
            if session_expires_at.tzinfo is None
            else session_expires_at.astimezone(UTC)
        )
        conn = ClientConnection(
            connection_id=connection_id,
            websocket=websocket,
            user_id=user_id,
            session_id=session_id,
            session_expires_at=normalized_expiry,
        )
        self._by_id[connection_id] = conn
        self._by_user.setdefault(user_id, set()).add(connection_id)
        self._by_session.setdefault(session_id, set()).add(connection_id)
        return connection_id

    async def unregister_connection(self, connection_id: UUID) -> None:
        conn = self._by_id.pop(connection_id, None)
        if conn is None:
            return
        user_conns = self._by_user.get(conn.user_id)
        became_offline = False
        if user_conns is not None:
            user_conns.discard(connection_id)
            if not user_conns:
                self._by_user.pop(conn.user_id, None)
                became_offline = True
        session_conns = self._by_session.get(conn.session_id)
        if session_conns is not None:
            session_conns.discard(connection_id)
            if not session_conns:
                self._by_session.pop(conn.session_id, None)
        if became_offline and self._offline_callback is not None:
            try:
                await self._offline_callback(conn.user_id)
            except Exception:
                logger.exception(
                    "Realtime offline callback failed",
                    extra={"event": "ws_offline_callback_failed", "user_id": str(conn.user_id)},
                )

    async def _safe_close(
        self,
        conn: ClientConnection,
        *,
        code: int,
        reason: str,
    ) -> None:
        try:
            async with conn.send_lock:
                await asyncio.wait_for(
                    conn.websocket.close(code=code, reason=reason),
                    timeout=self._send_timeout_seconds,
                )
        except Exception:
            logger.debug(
                "WebSocket close failed during eviction",
                extra={"event": "ws_close_failed", "connection_id": str(conn.connection_id)},
            )

    async def _deliver(self, conn: ClientConnection, event: dict[str, Any]) -> bool:
        now_utc = datetime.now(UTC)
        if now_utc >= conn.session_expires_at:
            await self.unregister_connection(conn.connection_id)
            await self._safe_close(
                conn,
                code=WS_CLOSE_SESSION_INVALID,
                reason="Session expired",
            )
            return False

        try:
            async with conn.send_lock:
                await asyncio.wait_for(
                    conn.websocket.send_json(event),
                    timeout=self._send_timeout_seconds,
                )
        except Exception:
            await self.unregister_connection(conn.connection_id)
            logger.debug(
                "Evicted unreachable WebSocket connection",
                extra={"event": "ws_send_evict", "connection_id": str(conn.connection_id)},
            )
            return False
        return True

    async def send_to_connection(self, connection_id: UUID, event: dict[str, Any]) -> bool:
        conn = self._by_id.get(connection_id)
        if conn is None:
            return False
        return await self._deliver(conn, event)

    async def close_connection(
        self,
        connection_id: UUID,
        *,
        code: int,
        reason: str,
    ) -> None:
        conn = self._by_id.get(connection_id)
        if conn is None:
            return
        await self.unregister_connection(connection_id)
        await self._safe_close(conn, code=code, reason=reason)

    async def publish_to_user(self, user_id: UUID, event: dict[str, Any]) -> int:
        connection_ids = list(self._by_user.get(user_id, ()))
        if not connection_ids:
            return 0
        delivered = 0
        for connection_id in connection_ids:
            conn = self._by_id.get(connection_id)
            if conn is None:
                continue
            if await self._deliver(conn, event):
                delivered += 1
        return delivered

    async def publish_to_users(
        self,
        user_ids: Iterable[UUID],
        event: dict[str, Any],
    ) -> int:
        delivered = 0
        for user_id in set(user_ids):
            delivered += await self.publish_to_user(user_id, event)
        return delivered

    async def disconnect_sessions(self, session_ids: Iterable[UUID]) -> int:
        closed = 0
        for session_id in set(session_ids):
            connection_ids = list(self._by_session.get(session_id, ()))
            for connection_id in connection_ids:
                conn = self._by_id.get(connection_id)
                if conn is None:
                    continue
                await self.unregister_connection(connection_id)
                await self._safe_close(
                    conn,
                    code=WS_CLOSE_SESSION_INVALID,
                    reason="Session revoked",
                )
                closed += 1
        return closed

    async def disconnect_user(self, user_id: UUID) -> int:
        connection_ids = list(self._by_user.get(user_id, ()))
        closed = 0
        for connection_id in connection_ids:
            conn = self._by_id.get(connection_id)
            if conn is None:
                continue
            await self.unregister_connection(connection_id)
            await self._safe_close(
                conn,
                code=WS_CLOSE_SESSION_INVALID,
                reason="Session revoked",
            )
            closed += 1
        return closed

    async def update_session_expiry(
        self,
        session_id: UUID,
        new_expires_at: datetime,
    ) -> None:
        normalized_expiry = (
            new_expires_at.replace(tzinfo=UTC)
            if new_expires_at.tzinfo is None
            else new_expires_at.astimezone(UTC)
        )
        for connection_id in list(self._by_session.get(session_id, ())):
            conn = self._by_id.get(connection_id)
            if conn is not None:
                conn.session_expires_at = normalized_expiry
