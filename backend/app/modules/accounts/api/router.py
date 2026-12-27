from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.rate_limit import RateLimiter, extract_client_ip
from app.modules.accounts.api.dependencies import (
    get_app_settings,
    get_current_user,
    get_db_session,
    get_email_sender,
    get_rate_limiter,
    get_session_disconnector,
)
from app.modules.accounts.api.schemas import (
    AuthSessionResponse,
    DirectorySearchResponse,
    DirectoryUserEntryResponse,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    PasswordRecoveryConfirmPayload,
    PasswordRecoveryRequestPayload,
    PasswordRecoveryValidatePayload,
    RecoveryTokenValidResponse,
    RefreshRequest,
    RegisterRequest,
    UpdateDisplayNameRequest,
    UserProfile,
)
from app.modules.accounts.application.email_dispatch import dispatch_email_safely
from app.modules.accounts.application.service import AccountsService
from app.modules.accounts.domain.entities import UserAccount
from app.modules.accounts.domain.ports import EmailSender, SessionDisconnector

accounts_router = APIRouter(prefix="/api/v1", tags=["accounts"])


def _get_client_ip(request: Request, settings: Settings) -> str:
    return extract_client_ip(
        client_host=request.client.host if request.client else None,
        x_forwarded_for=request.headers.get("x-forwarded-for"),
        trust_proxy_headers=settings.trust_proxy_headers,
        trusted_proxy_count=settings.trusted_proxy_count,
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


def _extract_optional_bearer_token(request: Request) -> str | None:
    auth_header = request.headers.get("authorization")
    if not auth_header:
        return None
    parts = auth_header.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


@accounts_router.post(
    "/auth/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def logout(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    session_disconnector: Annotated[SessionDisconnector, Depends(get_session_disconnector)],
    payload: LogoutRequest | None = None,
) -> Response:
    service = AccountsService(
        session=session,
        settings=settings,
        rate_limiter=rate_limiter,
        session_disconnector=session_disconnector,
    )
    await service.logout(
        bearer_token=_extract_optional_bearer_token(request),
        refresh_token=payload.refresh_token if payload is not None else None,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@accounts_router.get(
    "/users/me",
    response_model=UserProfile,
    status_code=status.HTTP_200_OK,
)
async def get_me(
    current_user: Annotated[UserAccount, Depends(get_current_user)],
) -> UserProfile:
    return UserProfile.from_entity(current_user)


@accounts_router.get(
    "/users/search",
    response_model=DirectorySearchResponse,
    status_code=status.HTTP_200_OK,
)
async def search_users(
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    q: Annotated[str, Query(max_length=100)] = "",
) -> DirectorySearchResponse:
    service = AccountsService(
        session=session,
        settings=settings,
        rate_limiter=rate_limiter,
    )
    entries = await service.search_directory(
        current_user_id=current_user.id,
        raw_query=q,
    )
    return DirectorySearchResponse(
        items=[DirectoryUserEntryResponse.from_entity(entry) for entry in entries]
    )


@accounts_router.patch(
    "/users/me",
    response_model=UserProfile,
    status_code=status.HTTP_200_OK,
)
async def update_me(
    payload: UpdateDisplayNameRequest,
    current_user: Annotated[UserAccount, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> UserProfile:
    service = AccountsService(
        session=session,
        settings=settings,
        rate_limiter=rate_limiter,
    )
    return await service.update_display_name(user_id=current_user.id, payload=payload)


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
    session_disconnector: Annotated[SessionDisconnector, Depends(get_session_disconnector)],
) -> AuthSessionResponse:
    service = AccountsService(
        session=session,
        settings=settings,
        rate_limiter=rate_limiter,
        session_disconnector=session_disconnector,
    )
    return await service.refresh(
        payload,
        client_ip=_get_client_ip(request, settings),
    )


@accounts_router.post(
    "/auth/password-recovery/request",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def request_password_recovery(
    payload: PasswordRecoveryRequestPayload,
    request: Request,
    background_tasks: BackgroundTasks,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
) -> MessageResponse:
    service = AccountsService(
        session=session,
        settings=settings,
        rate_limiter=rate_limiter,
    )
    response, recovery_email = await service.request_password_recovery(
        payload,
        client_ip=_get_client_ip(request, settings),
    )
    if recovery_email is not None:
        background_tasks.add_task(dispatch_email_safely, email_sender, recovery_email)
    return response


@accounts_router.post(
    "/auth/password-recovery/validate",
    response_model=RecoveryTokenValidResponse,
    status_code=status.HTTP_200_OK,
)
async def validate_password_recovery(
    payload: PasswordRecoveryValidatePayload,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> RecoveryTokenValidResponse:
    service = AccountsService(
        session=session,
        settings=settings,
        rate_limiter=rate_limiter,
    )
    return await service.validate_password_recovery(
        payload,
        client_ip=_get_client_ip(request, settings),
    )


@accounts_router.post(
    "/auth/password-recovery/confirm",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
)
async def confirm_password_recovery(
    payload: PasswordRecoveryConfirmPayload,
    request: Request,
    background_tasks: BackgroundTasks,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
    session_disconnector: Annotated[SessionDisconnector, Depends(get_session_disconnector)],
) -> MessageResponse:
    service = AccountsService(
        session=session,
        settings=settings,
        rate_limiter=rate_limiter,
        session_disconnector=session_disconnector,
    )
    response, changed_email = await service.confirm_password_recovery(
        payload,
        client_ip=_get_client_ip(request, settings),
    )
    background_tasks.add_task(dispatch_email_safely, email_sender, changed_email)
    return response
