from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from io import StringIO
from typing import Any

import httpx
import pytest

from app.core.logging import JsonFormatter
from app.modules.accounts.application.email_dispatch import dispatch_email_safely
from app.modules.accounts.domain.entities import EmailMessage
from app.modules.accounts.domain.errors import EmailDeliveryError
from app.modules.accounts.infrastructure.brevo_email import BrevoEmailSender
from app.modules.accounts.infrastructure.email_templates import (
    build_password_changed_email,
    build_password_recovery_email,
    build_sign_in_alert_email,
    build_welcome_email,
)
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender


def test_welcome_email_escapes_html_and_preserves_username_casing() -> None:
    msg = build_welcome_email(
        to_email="Alex@Example.com",
        display_name='<script>alert("x")</script>',
        username="Alex_Rivera",
    )
    assert msg.email_type == "welcome"
    assert msg.subject == "Welcome to RealTimeChat"
    assert "Alex_Rivera" in msg.text_content
    assert "Alex_Rivera" in msg.html_content
    assert "<script>" not in msg.html_content
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;" in msg.html_content
    assert "no further verification" in msg.text_content.lower()


def test_sign_in_alert_email_contains_utc_timestamp_and_forgot_link() -> None:
    when = datetime(2026, 12, 23, 18, 45, 0, tzinfo=UTC)
    msg = build_sign_in_alert_email(
        to_email="Alex@Example.com",
        display_name="Alex & Co",
        signed_in_at=when,
        frontend_base_url="https://chat.example.com/",
    )
    assert msg.email_type == "sign_in_alert"
    assert msg.subject == "New sign-in to your RealTimeChat account"
    assert "2026-12-23 18:45 UTC" in msg.text_content
    assert "2026-12-23 18:45 UTC" in msg.html_content
    assert "https://chat.example.com/forgot-password" in msg.text_content
    assert "Alex &amp; Co" in msg.html_content


def test_password_recovery_email_builds_url_from_server_config_and_states_30_min() -> None:
    msg = build_password_recovery_email(
        to_email="Alex@Example.com",
        display_name="Alex Rivera",
        raw_token="rawSecretTok123",
        frontend_base_url="https://chat.example.com/",
    )
    assert msg.email_type == "password_recovery"
    assert msg.subject == "Reset your RealTimeChat password"
    expected_url = "https://chat.example.com/reset-password?token=rawSecretTok123"
    assert expected_url in msg.text_content
    assert expected_url in msg.html_content
    assert "30 minutes" in msg.text_content
    assert "invalidates" in msg.text_content.lower() or "earlier" in msg.text_content.lower()


def test_password_changed_email_contains_utc_timestamp_and_session_notice() -> None:
    when = datetime(2026, 12, 23, 19, 5, 0, tzinfo=UTC)
    msg = build_password_changed_email(
        to_email="Alex@Example.com",
        display_name="Alex Rivera",
        changed_at=when,
        frontend_base_url="https://chat.example.com",
    )
    assert msg.email_type == "password_changed"
    assert msg.subject == "Your RealTimeChat password was changed"
    assert "2026-12-23 19:05 UTC" in msg.text_content
    assert "https://chat.example.com/forgot-password" in msg.text_content
    assert "signed out" in msg.text_content.lower()


async def test_brevo_sender_posts_expected_payload_and_headers() -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["url"] = str(request.url)
        captured["api_key"] = request.headers.get("api-key")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(201, json={"messageId": "<msg-1>"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        sender = BrevoEmailSender(
            api_key="xkeysib-secret",
            from_address="no-reply@example.com",
            from_name="RealTimeChat",
            client=client,
            retry_delays=(0.0, 0.0),
        )
        msg = build_welcome_email(
            to_email="alex@example.com",
            display_name="Alex Rivera",
            username="Alex_Rivera",
        )
        await sender.send(msg)

    assert captured["method"] == "POST"
    assert captured["url"] == "https://api.brevo.com/v3/smtp/email"
    assert captured["api_key"] == "xkeysib-secret"
    assert captured["body"] == {
        "sender": {"name": "RealTimeChat", "email": "no-reply@example.com"},
        "to": [{"email": "alex@example.com", "name": "Alex Rivera"}],
        "subject": msg.subject,
        "textContent": msg.text_content,
        "htmlContent": msg.html_content,
    }


@pytest.mark.parametrize("status_code", [429, 500, 503])
async def test_brevo_sender_retries_transient_errors_up_to_twice(status_code: int) -> None:
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            return httpx.Response(status_code, json={"message": "transient"})
        return httpx.Response(201, json={"messageId": "<msg-ok>"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        sender = BrevoEmailSender(
            api_key="xkeysib-secret",
            from_address="no-reply@example.com",
            from_name="RealTimeChat",
            client=client,
            retry_delays=(0.0, 0.0),
        )
        await sender.send(
            build_welcome_email(
                to_email="alex@example.com",
                display_name="Alex",
                username="alex",
            )
        )

    assert attempts == 3


async def test_brevo_sender_retries_network_error_then_raises() -> None:
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ConnectTimeout("timed out")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        sender = BrevoEmailSender(
            api_key="xkeysib-secret",
            from_address="no-reply@example.com",
            from_name="RealTimeChat",
            client=client,
            retry_delays=(0.0, 0.0),
        )
        with pytest.raises(EmailDeliveryError):
            await sender.send(
                build_welcome_email(
                    to_email="alex@example.com",
                    display_name="Alex",
                    username="alex",
                )
            )

    assert attempts == 3


@pytest.mark.parametrize("status_code", [400, 401, 403])
async def test_brevo_sender_does_not_retry_client_errors(status_code: int) -> None:
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(status_code, json={"message": "bad config"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        sender = BrevoEmailSender(
            api_key="xkeysib-secret",
            from_address="no-reply@example.com",
            from_name="RealTimeChat",
            client=client,
            retry_delays=(0.0, 0.0),
        )
        with pytest.raises(EmailDeliveryError) as exc_info:
            await sender.send(
                build_password_recovery_email(
                    to_email="alex@example.com",
                    display_name="Alex",
                    raw_token="secretTokXYZ",
                    frontend_base_url="https://chat.example.com",
                )
            )

    assert attempts == 1
    assert exc_info.value.status_code == status_code
    assert exc_info.value.retryable is False


async def test_brevo_logs_redact_secrets_and_recovery_tokens() -> None:
    stream = StringIO()
    handler_log = logging.StreamHandler(stream)
    handler_log.setFormatter(JsonFormatter())
    target_logger = logging.getLogger("app.modules.accounts.infrastructure.brevo_email")
    old_handlers = list(target_logger.handlers)
    target_logger.handlers = [handler_log]
    target_logger.setLevel(logging.INFO)
    target_logger.propagate = False

    def http_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "unauthorized"})

    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(http_handler)) as client:
            sender = BrevoEmailSender(
                api_key="xkeysib-super-secret",
                from_address="no-reply@example.com",
                from_name="RealTimeChat",
                client=client,
                retry_delays=(0.0, 0.0),
            )
            with pytest.raises(EmailDeliveryError):
                await sender.send(
                    build_password_recovery_email(
                        to_email="alex@example.com",
                        display_name="Alex",
                        raw_token="verySecretRecoveryToken999",
                        frontend_base_url="https://chat.example.com",
                    )
                )
    finally:
        target_logger.handlers = old_handlers

    output = stream.getvalue()
    assert "xkeysib-super-secret" not in output
    assert "verySecretRecoveryToken999" not in output
    assert "alex@example.com" not in output


async def test_fake_email_sender_records_and_clears_messages() -> None:
    fake = FakeEmailSender()
    msg = build_welcome_email(to_email="a@b.com", display_name="A", username="user_a")
    await fake.send(msg)
    assert len(fake.outbox) == 1
    assert fake.outbox[0].subject == "Welcome to RealTimeChat"

    fake.clear()
    assert fake.outbox == []


async def test_dispatch_email_safely_swallows_delivery_errors() -> None:
    class _FailingSender:
        async def send(self, message: EmailMessage) -> None:
            raise EmailDeliveryError(f"failed {message.email_type}", status_code=503)

    msg = build_welcome_email(to_email="a@b.com", display_name="A", username="user_a")
    await dispatch_email_safely(_FailingSender(), msg)
