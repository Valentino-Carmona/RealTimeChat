from __future__ import annotations

import asyncio

from app.modules.accounts.domain.entities import EmailMessage
from app.modules.accounts.domain.errors import EmailDeliveryError


class FakeEmailSender:
    """In-memory EmailSender stub strictly restricted to APP_ENV=test."""

    def __init__(self) -> None:
        self._outbox: list[EmailMessage] = []
        self.fail_with: EmailDeliveryError | None = None
        self.delay_seconds: float = 0.0

    @property
    def outbox(self) -> list[EmailMessage]:
        return list(self._outbox)

    async def send(self, message: EmailMessage) -> None:
        if self.delay_seconds > 0:
            await asyncio.sleep(self.delay_seconds)
        if self.fail_with is not None:
            raise self.fail_with
        self._outbox.append(message)

    def clear(self) -> None:
        self._outbox.clear()
        self.fail_with = None
        self.delay_seconds = 0.0
