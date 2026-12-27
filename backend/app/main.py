from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings, get_settings
from app.core.database import build_async_engine, build_session_factory
from app.core.errors import build_error_payload, register_exception_handlers
from app.core.logging import configure_logging
from app.core.rate_limit import InMemoryRateLimiter, RateLimiter
from app.modules.accounts.api.router import accounts_router
from app.modules.accounts.api.test_router import test_outbox_router
from app.modules.accounts.domain.ports import EmailSender
from app.modules.accounts.infrastructure.brevo_email import BrevoEmailSender
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender
from app.modules.accounts.infrastructure.security import get_dummy_password_hash
from app.modules.conversations.api.router import conversations_router, search_router
from app.modules.messaging.api.router import messaging_router
from app.modules.messaging.api.test_router import test_messaging_router
from app.modules.realtime.api.router import realtime_router
from app.modules.realtime.domain.ports import RealtimeBroker
from app.modules.realtime.infrastructure.in_memory_broker import InMemoryRealtimeBroker
from app.modules.realtime.infrastructure.ticket_store import InMemoryWsTicketStore

logger = logging.getLogger(__name__)

_NO_STORE_PREFIXES = (
    "/api/v1/auth",
    "/api/v1/users/me",
    "/api/v1/users/search",
    "/api/v1/conversations",
    "/api/v1/search",
)
MAX_REQUEST_BODY_BYTES = 64 * 1024


def _build_email_sender(settings: Settings) -> EmailSender:
    if settings.app_env == "test" and settings.email_provider == "stub":
        return FakeEmailSender()
    return BrevoEmailSender(
        api_key=settings.brevo_api_key,
        from_address=settings.email_from_address,
        from_name=settings.email_from_name,
    )


def _needs_no_store(path: str) -> bool:
    return any(path == prefix or path.startswith(f"{prefix}/") for prefix in _NO_STORE_PREFIXES)


def create_app(
    settings: Settings | None = None,
    *,
    email_sender: EmailSender | None = None,
    rate_limiter: RateLimiter | None = None,
    realtime_broker: RealtimeBroker | None = None,
    ws_ticket_store: InMemoryWsTicketStore | None = None,
) -> FastAPI:
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)

    engine = build_async_engine(resolved_settings.database_url)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        get_dummy_password_hash()
        try:
            yield
        finally:
            await engine.dispose()

    docs_url = None if resolved_settings.app_env == "production" else "/docs"
    redoc_url = None if resolved_settings.app_env == "production" else "/redoc"
    openapi_url = None if resolved_settings.app_env == "production" else "/openapi.json"
    app = FastAPI(
        title="RealTimeChat API",
        version="0.1.0",
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
        lifespan=lifespan,
    )

    app.state.settings = resolved_settings
    app.state.db_engine = engine
    app.state.session_factory = build_session_factory(engine)
    app.state.email_sender = email_sender or _build_email_sender(resolved_settings)
    app.state.rate_limiter = rate_limiter or InMemoryRateLimiter()
    app.state.realtime_broker = realtime_broker or InMemoryRealtimeBroker()
    app.state.ws_ticket_store = ws_ticket_store or InMemoryWsTicketStore()

    register_exception_handlers(app)

    @app.middleware("http")
    async def security_headers_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if not request.url.path.startswith("/api/v1/__test__/"):
            raw_content_length = request.headers.get("content-length")
            if raw_content_length is not None:
                try:
                    if int(raw_content_length) > MAX_REQUEST_BODY_BYTES:
                        return JSONResponse(
                            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                            content=build_error_payload(
                                code="payload_too_large",
                                message="Request body is too large.",
                            ),
                        )
                except ValueError:
                    return JSONResponse(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        content=build_error_payload(
                            code="invalid_request",
                            message="Invalid Content-Length header.",
                        ),
                    )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = (
            "accelerometer=(), camera=(), geolocation=(), gyroscope=(), "
            "magnetometer=(), microphone=(), payment=(), usb=()"
        )
        if request.url.path.startswith("/api/"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'"
            )
        if resolved_settings.app_env in {"staging", "production"}:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if _needs_no_store(request.url.path):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Retry-After"],
    )

    @app.get("/health", tags=["system"])
    async def health(request: Request) -> JSONResponse:
        db_engine: AsyncEngine = request.app.state.db_engine
        try:
            async with db_engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        except Exception:
            logger.warning("Health check database probe failed", extra={"event": "health_db_fail"})
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"status": "unavailable"},
            )
        return JSONResponse(status_code=status.HTTP_200_OK, content={"status": "ok"})

    app.include_router(accounts_router)
    app.include_router(conversations_router)
    app.include_router(search_router)
    app.include_router(messaging_router)
    app.include_router(realtime_router)

    if resolved_settings.app_env == "test" and resolved_settings.email_provider == "stub":
        app.include_router(test_outbox_router)
        app.include_router(test_messaging_router)

    return app
