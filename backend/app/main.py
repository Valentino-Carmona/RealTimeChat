from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.types import ASGIApp, Message, Receive, Scope, Send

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
from app.modules.blocking.api.router import blocking_router
from app.modules.conversations.api.router import conversations_router, search_router
from app.modules.messaging.api.router import messaging_router
from app.modules.messaging.api.test_router import test_messaging_router
from app.modules.messaging.application.realtime_lifecycle import RealtimeLifecycleService
from app.modules.realtime.api.router import realtime_router
from app.modules.realtime.domain.ports import RealtimeBroker
from app.modules.realtime.infrastructure.in_memory_broker import InMemoryRealtimeBroker
from app.modules.realtime.infrastructure.ticket_store import InMemoryWsTicketStore
from app.modules.realtime.infrastructure.typing_tracker import InMemoryTypingTracker

logger = logging.getLogger(__name__)

_NO_STORE_PREFIXES = (
    "/api/v1/auth",
    "/api/v1/users/me",
    "/api/v1/users/search",
    "/api/v1/conversations",
    "/api/v1/search",
    "/api/v1/blocks",
)
MAX_REQUEST_BODY_BYTES = 64 * 1024
_BODY_EXEMPT_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class _RequestBodyLimitMiddleware:
    """Enforce MAX_REQUEST_BODY_BYTES for both Content-Length and chunked HTTP bodies."""

    def __init__(self, app: ASGIApp, *, max_bytes: int = MAX_REQUEST_BODY_BYTES) -> None:
        self._app = app
        self._max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        path: str = scope.get("path", "")
        method: str = scope.get("method", "GET").upper()
        if path.startswith("/api/v1/__test__/") or method in _BODY_EXEMPT_METHODS:
            await self._app(scope, receive, send)
            return

        content_length_raw: bytes | None = None
        for name, value in scope.get("headers", ()):
            if name.lower() == b"content-length":
                content_length_raw = value
                break

        if content_length_raw is not None:
            try:
                content_length = int(content_length_raw.decode("ascii"))
            except (UnicodeDecodeError, ValueError):
                response = JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content=build_error_payload(
                        code="invalid_request",
                        message="Invalid Content-Length header.",
                    ),
                )
                await response(scope, receive, send)
                return
            if content_length > self._max_bytes:
                response = JSONResponse(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    content=build_error_payload(
                        code="payload_too_large",
                        message="Request body is too large.",
                    ),
                )
                await response(scope, receive, send)
                return
            if content_length < 0:
                response = JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content=build_error_payload(
                        code="invalid_request",
                        message="Invalid Content-Length header.",
                    ),
                )
                await response(scope, receive, send)
                return
            await self._app(scope, receive, send)
            return

        chunks: list[bytes] = []
        total_bytes = 0
        more_body = True
        while more_body:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            body_chunk = message.get("body", b"")
            total_bytes += len(body_chunk)
            if total_bytes > self._max_bytes:
                response = JSONResponse(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    content=build_error_payload(
                        code="payload_too_large",
                        message="Request body is too large.",
                    ),
                )
                await response(scope, receive, send)
                return
            if body_chunk:
                chunks.append(body_chunk)
            more_body = bool(message.get("more_body", False))

        buffered_body = b"".join(chunks)
        body_sent = False

        async def replay_receive() -> Message:
            nonlocal body_sent
            if not body_sent:
                body_sent = True
                return {"type": "http.request", "body": buffered_body, "more_body": False}
            return {"type": "http.disconnect"}

        await self._app(scope, replay_receive, send)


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
            typing_tracker = getattr(_app.state, "typing_tracker", None)
            if typing_tracker is not None:
                typing_tracker.clear_all()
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
    app.state.typing_tracker = InMemoryTypingTracker()
    lifecycle_service = RealtimeLifecycleService(
        session_factory=app.state.session_factory,
        realtime_broker=app.state.realtime_broker,
        typing_tracker=app.state.typing_tracker,
    )
    app.state.typing_tracker.set_expiry_callback(lifecycle_service.on_typing_expiry)
    app.state.realtime_lifecycle_handler = lifecycle_service
    app.state.conversation_receipt_hook = lifecycle_service
    app.state.block_presence_notifier = lifecycle_service

    async def _on_user_offline(user_id: UUID) -> None:
        await lifecycle_service.on_user_disconnected(user_id=user_id)

    app.state.realtime_broker.set_offline_callback(_on_user_offline)

    register_exception_handlers(app)

    app.add_middleware(_RequestBodyLimitMiddleware, max_bytes=MAX_REQUEST_BODY_BYTES)

    @app.middleware("http")
    async def security_headers_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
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
    app.include_router(blocking_router)
    app.include_router(conversations_router)
    app.include_router(search_router)
    app.include_router(messaging_router)
    app.include_router(realtime_router)

    if resolved_settings.app_env == "test" and resolved_settings.email_provider == "stub":
        app.include_router(test_outbox_router)
        app.include_router(test_messaging_router)

    return app
