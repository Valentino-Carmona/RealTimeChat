from __future__ import annotations

import logging

from app.modules.accounts.domain.entities import EmailMessage
from app.modules.accounts.domain.errors import EmailDeliveryError
from app.modules.accounts.domain.ports import EmailSender

logger = logging.getLogger(__name__)


async def dispatch_email_safely(sender: EmailSender, message: EmailMessage) -> None:
    """Send email in background without ever bubbling failures into the primary request."""
    try:
        await sender.send(message)
    except EmailDeliveryError as exc:
        logger.warning(
            "Transactional email dispatch failed",
            extra={
                "event": "email_dispatch_failed",
                "email_type": message.email_type,
                "status_code": exc.status_code,
                "outcome": "failed",
            },
        )
    except Exception:
        logger.exception(
            "Unexpected transactional email dispatch error",
            extra={
                "event": "email_dispatch_failed",
                "email_type": message.email_type,
                "outcome": "unexpected_error",
            },
        )
