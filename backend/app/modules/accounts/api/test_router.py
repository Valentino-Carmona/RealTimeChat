from __future__ import annotations

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel

from app.core.rate_limit import RateLimiter
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender

test_outbox_router = APIRouter(prefix="/api/v1/__test__", tags=["test-only"])


class CapturedEmailResponse(BaseModel):
    to_email: str
    to_name: str
    subject: str
    text_content: str
    html_content: str
    email_type: str


def _get_fake_sender(request: Request) -> FakeEmailSender:
    sender = request.app.state.email_sender
    if not isinstance(sender, FakeEmailSender):
        raise RuntimeError("Test outbox router requires FakeEmailSender.")
    return sender


@test_outbox_router.get("/outbox", response_model=list[CapturedEmailResponse])
async def get_outbox(request: Request) -> list[CapturedEmailResponse]:
    sender = _get_fake_sender(request)
    return [
        CapturedEmailResponse(
            to_email=msg.to_email,
            to_name=msg.to_name,
            subject=msg.subject,
            text_content=msg.text_content,
            html_content=msg.html_content,
            email_type=msg.email_type,
        )
        for msg in sender.outbox
    ]


@test_outbox_router.delete("/outbox", status_code=status.HTTP_204_NO_CONTENT)
async def clear_outbox(request: Request) -> Response:
    sender = _get_fake_sender(request)
    sender.clear()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@test_outbox_router.delete("/rate-limits", status_code=status.HTTP_204_NO_CONTENT)
async def clear_rate_limits(request: Request) -> Response:
    limiter: RateLimiter = request.app.state.rate_limiter
    limiter.reset_all()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
