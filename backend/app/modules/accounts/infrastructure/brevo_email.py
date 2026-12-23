from __future__ import annotations

import asyncio
import logging

import httpx

from app.modules.accounts.domain.entities import EmailMessage
from app.modules.accounts.domain.errors import EmailDeliveryError

logger = logging.getLogger(__name__)

BREVO_SMTP_EMAIL_URL = "https://api.brevo.com/v3/smtp/email"
_DEFAULT_TIMEOUT = httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0)
_DEFAULT_RETRY_DELAYS = (0.5, 1.5)


class BrevoEmailSender:
    def __init__(
        self,
        *,
        api_key: str,
        from_address: str,
        from_name: str,
        client: httpx.AsyncClient | None = None,
        retry_delays: tuple[float, ...] = _DEFAULT_RETRY_DELAYS,
    ) -> None:
        self._api_key = api_key
        self._from_address = from_address
        self._from_name = from_name
        self._client = client
        self._retry_delays = retry_delays

    async def send(self, message: EmailMessage) -> None:
        payload: dict[str, object] = {
            "sender": {
                "name": self._from_name,
                "email": self._from_address,
            },
            "to": [
                {
                    "email": message.to_email,
                    "name": message.to_name,
                }
            ],
            "subject": message.subject,
            "textContent": message.text_content,
            "htmlContent": message.html_content,
        }
        headers = {
            "api-key": self._api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        max_attempts = 1 + len(self._retry_delays)
        if self._client is not None:
            await self._send_with_retries(self._client, payload, headers, message, max_attempts)
            return

        async with httpx.AsyncClient(timeout=_DEFAULT_TIMEOUT) as client:
            await self._send_with_retries(client, payload, headers, message, max_attempts)

    async def _send_with_retries(
        self,
        client: httpx.AsyncClient,
        payload: dict[str, object],
        headers: dict[str, str],
        message: EmailMessage,
        max_attempts: int,
    ) -> None:
        last_error: EmailDeliveryError | None = None

        for attempt in range(1, max_attempts + 1):
            try:
                response = await client.post(
                    BREVO_SMTP_EMAIL_URL,
                    json=payload,
                    headers=headers,
                    timeout=_DEFAULT_TIMEOUT,
                )
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_error = EmailDeliveryError(
                    "Email provider network or timeout failure.",
                    retryable=True,
                )
                logger.warning(
                    "Transactional email delivery attempt failed",
                    extra={
                        "event": "email_delivery_attempt",
                        "email_type": message.email_type,
                        "provider": "brevo",
                        "attempt": attempt,
                        "status_code": None,
                        "outcome": "network_error",
                    },
                )
                if attempt < max_attempts:
                    await asyncio.sleep(self._retry_delays[attempt - 1])
                    continue
                raise last_error from exc

            status_code = response.status_code
            if 200 <= status_code < 300:
                logger.info(
                    "Transactional email delivered",
                    extra={
                        "event": "email_delivery_attempt",
                        "email_type": message.email_type,
                        "provider": "brevo",
                        "attempt": attempt,
                        "status_code": status_code,
                        "outcome": "sent",
                    },
                )
                return

            retryable = status_code == 429 or status_code >= 500
            last_error = EmailDeliveryError(
                f"Email provider returned HTTP {status_code}.",
                status_code=status_code,
                retryable=retryable,
            )
            logger.warning(
                "Transactional email delivery rejected",
                extra={
                    "event": "email_delivery_attempt",
                    "email_type": message.email_type,
                    "provider": "brevo",
                    "attempt": attempt,
                    "status_code": status_code,
                    "outcome": "retryable_error" if retryable else "client_error",
                },
            )
            if retryable and attempt < max_attempts:
                await asyncio.sleep(self._retry_delays[attempt - 1])
                continue
            raise last_error

        if last_error is not None:
            raise last_error
