from __future__ import annotations

import html
from datetime import UTC, datetime

from app.modules.accounts.domain.entities import EmailMessage


def _format_utc(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def _normalize_base_url(frontend_base_url: str) -> str:
    return frontend_base_url.strip().rstrip("/")


def build_welcome_email(
    *,
    to_email: str,
    display_name: str,
    username: str,
) -> EmailMessage:
    safe_name = html.escape(display_name, quote=True)
    safe_username = html.escape(username, quote=True)

    text_content = (
        f"Hello {display_name},\n\n"
        f"Welcome to RealTimeChat. Your personal account has been created "
        f"with the username @{username}.\n\n"
        "No further verification step is needed. You can start using your account right away.\n"
    )
    html_content = (
        f"<p>Hello {safe_name},</p>"
        "<p>Welcome to <strong>RealTimeChat</strong>. Your personal account has been created "
        f"with the username <strong>@{safe_username}</strong>.</p>"
        "<p>No further verification step is needed. "
        "You can start using your account right away.</p>"
    )
    return EmailMessage(
        to_email=to_email,
        to_name=display_name,
        subject="Welcome to RealTimeChat",
        text_content=text_content,
        html_content=html_content,
        email_type="welcome",
    )


def build_sign_in_alert_email(
    *,
    to_email: str,
    display_name: str,
    signed_in_at: datetime,
    frontend_base_url: str,
) -> EmailMessage:
    timestamp = _format_utc(signed_in_at)
    forgot_url = f"{_normalize_base_url(frontend_base_url)}/forgot-password"
    safe_name = html.escape(display_name, quote=True)
    safe_timestamp = html.escape(timestamp, quote=True)
    safe_forgot_url = html.escape(forgot_url, quote=True)

    text_content = (
        f"Hello {display_name},\n\n"
        f"We noticed a new sign-in to your RealTimeChat account at {timestamp}.\n\n"
        "If this was you, no action is needed. "
        f"If you did not sign in, reset your password right away at {forgot_url}.\n"
    )
    html_content = (
        f"<p>Hello {safe_name},</p>"
        "<p>We noticed a new sign-in to your RealTimeChat account at "
        f"<strong>{safe_timestamp}</strong>.</p>"
        "<p>If this was you, no action is needed. If you did not sign in, "
        f'reset your password right away: <a href="{safe_forgot_url}">{safe_forgot_url}</a>.</p>'
    )
    return EmailMessage(
        to_email=to_email,
        to_name=display_name,
        subject="New sign-in to your RealTimeChat account",
        text_content=text_content,
        html_content=html_content,
        email_type="sign_in_alert",
    )


def build_password_recovery_email(
    *,
    to_email: str,
    display_name: str,
    raw_token: str,
    frontend_base_url: str,
) -> EmailMessage:
    reset_url = f"{_normalize_base_url(frontend_base_url)}/reset-password?token={raw_token}"
    safe_name = html.escape(display_name, quote=True)
    safe_reset_url = html.escape(reset_url, quote=True)

    text_content = (
        f"Hello {display_name},\n\n"
        "We received a request to reset your RealTimeChat password.\n\n"
        f"Use this single-use link to choose a new password:\n{reset_url}\n\n"
        "This link expires in 30 minutes. Requesting a newer recovery link immediately "
        "invalidates any earlier unused link.\n\n"
        "If you did not request this change, you can safely ignore this email.\n"
    )
    html_content = (
        f"<p>Hello {safe_name},</p>"
        "<p>We received a request to reset your RealTimeChat password.</p>"
        "<p>Use this single-use link to choose a new password: "
        f'<a href="{safe_reset_url}">Reset your password</a></p>'
        "<p>This link expires in <strong>30 minutes</strong>. Requesting a newer recovery link "
        "immediately invalidates any earlier unused link.</p>"
        "<p>If you did not request this change, you can safely ignore this email.</p>"
    )
    return EmailMessage(
        to_email=to_email,
        to_name=display_name,
        subject="Reset your RealTimeChat password",
        text_content=text_content,
        html_content=html_content,
        email_type="password_recovery",
    )


def build_password_changed_email(
    *,
    to_email: str,
    display_name: str,
    changed_at: datetime,
    frontend_base_url: str,
) -> EmailMessage:
    timestamp = _format_utc(changed_at)
    forgot_url = f"{_normalize_base_url(frontend_base_url)}/forgot-password"
    safe_name = html.escape(display_name, quote=True)
    safe_timestamp = html.escape(timestamp, quote=True)
    safe_forgot_url = html.escape(forgot_url, quote=True)

    text_content = (
        f"Hello {display_name},\n\n"
        f"Your RealTimeChat password was changed at {timestamp}.\n\n"
        "All active sessions across your devices have been signed out for your security.\n\n"
        "If you did not make this change, request another password reset immediately at "
        f"{forgot_url}.\n"
    )
    html_content = (
        f"<p>Hello {safe_name},</p>"
        f"<p>Your RealTimeChat password was changed at <strong>{safe_timestamp}</strong>.</p>"
        "<p>All active sessions across your devices have been signed out for your security.</p>"
        "<p>If you did not make this change, request another password reset immediately: "
        f'<a href="{safe_forgot_url}">{safe_forgot_url}</a>.</p>'
    )
    return EmailMessage(
        to_email=to_email,
        to_name=display_name,
        subject="Your RealTimeChat password was changed",
        text_content=text_content,
        html_content=html_content,
        email_type="password_changed",
    )
