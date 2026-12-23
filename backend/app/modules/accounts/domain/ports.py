from __future__ import annotations

from typing import Protocol

from app.modules.accounts.domain.entities import EmailMessage


class EmailSender(Protocol):
    async def send(self, message: EmailMessage) -> None:
        """Deliver one transactional email or raise EmailDeliveryError."""
        ...
