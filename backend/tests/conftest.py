from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import AsyncGenerator
from pathlib import Path
from urllib.parse import urlparse

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.config import Settings
from app.core.rate_limit import InMemoryRateLimiter
from app.main import create_app
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_TEST_DB_URL = (
    "postgresql+asyncpg://realtimechat:realtimechat@localhost:5432/realtimechat_test"
)


def get_test_database_url() -> str:
    return os.getenv("TEST_DATABASE_URL", DEFAULT_TEST_DB_URL)


@pytest.fixture(scope="session")
def migrated_database_url() -> str:
    db_url = get_test_database_url()
    db_name = urlparse(db_url).path.lstrip("/")
    if os.getenv("CI", "").lower() != "true" and "test" not in db_name.lower():
        raise RuntimeError(
            f"Refusing to run destructive integration tests against database '{db_name}'. "
            "Set TEST_DATABASE_URL to a dedicated database whose name contains 'test'."
        )
    env = os.environ.copy()
    env["DATABASE_URL"] = db_url
    env["DATABASE_MIGRATION_URL"] = db_url
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=env,
        check=True,
    )
    return db_url


@pytest.fixture
def test_settings(migrated_database_url: str) -> Settings:
    return Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL=migrated_database_url,
        DATABASE_MIGRATION_URL=migrated_database_url,
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-chars",
        CORS_ALLOWED_ORIGINS="http://localhost:5173",
        FRONTEND_BASE_URL="http://localhost:5173",
        SESSION_INACTIVITY_DAYS=30,
        EMAIL_PROVIDER="stub",
        TRUST_PROXY_HEADERS=False,
    )


@pytest.fixture
def fake_email_sender() -> FakeEmailSender:
    return FakeEmailSender()


@pytest.fixture
def rate_limiter() -> InMemoryRateLimiter:
    return InMemoryRateLimiter()


@pytest.fixture
async def app(
    test_settings: Settings,
    fake_email_sender: FakeEmailSender,
    rate_limiter: InMemoryRateLimiter,
) -> AsyncGenerator[FastAPI]:
    application = create_app(
        test_settings,
        email_sender=fake_email_sender,
        rate_limiter=rate_limiter,
    )
    engine: AsyncEngine = application.state.db_engine
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE TABLE message_receipts, user_blocks, messages, conversation_members, "
                "conversations, password_reset_tokens, device_sessions, users "
                "RESTART IDENTITY CASCADE"
            )
        )
    try:
        yield application
    finally:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "TRUNCATE TABLE message_receipts, user_blocks, messages, conversation_members, "
                    "conversations, password_reset_tokens, device_sessions, users "
                    "RESTART IDENTITY CASCADE"
                )
            )
        await engine.dispose()
        fake_email_sender.clear()
        rate_limiter.reset_all()


@pytest.fixture
async def client(app: FastAPI) -> AsyncGenerator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client


@pytest.fixture
async def db_session(app: FastAPI) -> AsyncGenerator[AsyncSession]:
    async with app.state.session_factory() as session:
        yield session
