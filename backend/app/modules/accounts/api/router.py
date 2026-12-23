from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.rate_limit import RateLimiter, extract_client_ip
from app.modules.accounts.api.dependencies import (
    get_app_settings,
    get_db_session,
    get_email_sender,
    get_rate_limiter,
)
from app.modules.accounts.api.schemas import (
    AuthSessionResponse,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
)
from app.modules.accounts.application.email_dispatch import dispatch_email_safely
from app.modules.accounts.application.service import AccountsService
from app.modules.accounts.domain.ports import EmailSender

accounts_router = APIRouter(prefix="/api/v1", tags=["accounts"])


def _get_client_ip(request: Request, settings: Settings) -> str:
    return extract_client_ip(
        client_host=request.client.host if request.client else None,
        x_forwarded_for=request.headers.get("x-forwarded-for"),
        trust_proxy_headers=settings.trust_proxy_headers,
    )


@accounts_router.post(
    "/auth/register",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    payload: RegisterRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
) -> AuthSessionResponse:
    service = AccountsService(
        session=session,
        settings=settings,
        rate_limiter=rate_limiter,
    )
    response, welcome_email = await service.register(
        payload,
        client_ip=_get_client_ip(request, settings),
    )
    background_tasks.add_task(dispatch_email_safely, email_sender, welcome_email)
    return response


@accounts_router.post(
    "/auth/login",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_200_OK,
)
async def login(
    payload: LoginRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
) -> AuthSessionResponse:
    service = AccountsService(
        session=session,
        settings=settings,
        rate_limiter=rate_limiter,
    )
    response, sign_in_alert_email = await service.login(
        payload,
        client_ip=_get_client_ip(request, settings),
    )
    background_tasks.add_task(dispatch_email_safely, email_sender, sign_in_alert_email)
    return response


@accounts_router.post(
    "/auth/refresh",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_200_OK,
)
async def refresh(
    payload: RefreshRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> AuthSessionResponse:
    service = AccountsService(
        session=session,
        settings=settings,
        rate_limiter=rate_limiter,
    )
    return await service.refresh(
        payload,
        client_ip=_get_client_ip(request, settings),
    )
