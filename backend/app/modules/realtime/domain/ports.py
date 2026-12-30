from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

OfflineCallback = Callable[[UUID], Awaitable[None]]


class RealtimeConnection(Protocol):
    async def send_json(self, data: Any) -> None: ...

    async def close(self, code: int = 1000, reason: str | None = None) -> None: ...


class ConnectionLimitExceededError(Exception):
    """Raised when registering a WebSocket connection exceeds configured limits."""


class RealtimeBroker(Protocol):
    def can_accept_connection(self, *, user_id: UUID, session_id: UUID) -> bool:
        """Return whether a new connection is within user, session, and global limits."""
        ...

    async def register_connection(
        self,
        *,
        websocket: RealtimeConnection,
        user_id: UUID,
        session_id: UUID,
        session_expires_at: datetime,
    ) -> UUID:
        """Register an authenticated WebSocket connection and return its connection_id."""
        ...

    async def unregister_connection(self, connection_id: UUID) -> None:
        """Remove a WebSocket connection if still registered."""
        ...

    async def send_to_connection(self, connection_id: UUID, event: dict[str, Any]) -> bool:
        """Deliver an event to a single registered connection under its send lock."""
        ...

    async def close_connection(
        self,
        connection_id: UUID,
        *,
        code: int,
        reason: str,
    ) -> None:
        """Unregister and close a single connection under its send lock."""
        ...

    async def publish_to_user(self, user_id: UUID, event: dict[str, Any]) -> int:
        """Deliver an event to all active non-expired connections of a user."""
        ...

    async def publish_to_users(
        self,
        user_ids: Iterable[UUID],
        event: dict[str, Any],
    ) -> int:
        """Deliver a shared event to all active non-expired connections of the given users."""
        ...

    async def disconnect_sessions(self, session_ids: Iterable[UUID]) -> int:
        """Immediately close all active sockets belonging to the specified session IDs."""
        ...

    async def disconnect_user(self, user_id: UUID) -> int:
        """Immediately close all active sockets belonging to the specified user."""
        ...

    async def update_session_expiry(
        self,
        session_id: UUID,
        new_expires_at: datetime,
    ) -> None:
        """Update cached session_expires_at across active sockets for a refreshed session."""
        ...

    def active_connection_count(self) -> int:
        """Return the number of currently registered connections."""
        ...

    def is_user_online(self, user_id: UUID) -> bool:
        """Return whether the user has at least one active WebSocket connection."""
        ...

    def set_offline_callback(self, callback: OfflineCallback | None) -> None:
        """Register the callback invoked when a user's active connections drop 1 -> 0."""
        ...


class RealtimeLifecycleHandler(Protocol):
    async def on_user_connected(self, *, user_id: UUID, became_online: bool) -> None:
        """Handle delivery catch-up and online presence broadcast after WS registration."""
        ...

    async def on_user_disconnected(self, *, user_id: UUID) -> None:
        """Handle last_seen_at persistence, typing clear, and offline presence broadcast."""
        ...

    async def on_typing_signal(
        self,
        *,
        user_id: UUID,
        conversation_id: UUID,
        is_typing: bool,
    ) -> None:
        """Validate and propagate an ephemeral typing_start or typing_stop signal."""
        ...
