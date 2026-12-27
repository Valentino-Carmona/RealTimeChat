from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.modules.accounts.domain.entities import EmailMessage


class EmailSender(Protocol):
    async def send(self, message: EmailMessage) -> None:
        """Deliver one transactional email or raise EmailDeliveryError."""
        ...


class SessionDisconnector(Protocol):
    async def disconnect_sessions(self, session_ids: Iterable[UUID]) -> int:
        """Immediately terminate live connections bound to the given session IDs."""
        ...

    async def disconnect_user(self, user_id: UUID) -> int:
        """Immediately terminate live connections bound to the given user ID."""
        ...

    async def update_session_expiry(
        self,
        session_id: UUID,
        new_expires_at: datetime,
    ) -> None:
        """Update cached session expiry timestamp for active connections of a session."""
        ...
