from __future__ import annotations

from fastapi import FastAPI

from app.core.config import Settings, get_settings
from app.core.database import build_async_engine, build_session_factory
from app.core.logging import configure_logging
from app.core.rate_limit import InMemoryRateLimiter, RateLimiter
from app.modules.accounts.domain.ports import EmailSender
from app.modules.accounts.infrastructure.brevo_email import BrevoEmailSender
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender


def _build_email_sender(settings: Settings) -> EmailSender:
    if settings.app_env == "test" and settings.email_provider == "stub":
        return FakeEmailSender()
    return BrevoEmailSender(
        api_key=settings.brevo_api_key,
        from_address=settings.email_from_address,
        from_name=settings.email_from_name,
    )


def create_app(
    settings: Settings | None = None,
    *,
    email_sender: EmailSender | None = None,
    rate_limiter: RateLimiter | None = None,
) -> FastAPI:
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)

    app = FastAPI(title="RealTimeChat API", version="0.1.0")
    engine = build_async_engine(resolved_settings.database_url)
    app.state.settings = resolved_settings
    app.state.db_engine = engine
    app.state.session_factory = build_session_factory(engine)
    app.state.email_sender = email_sender or _build_email_sender(resolved_settings)
    app.state.rate_limiter = rate_limiter or InMemoryRateLimiter()
    return app
