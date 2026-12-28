from __future__ import annotations

from app.core.errors import AppError


class SelfBlockNotAllowedError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=400,
            code="self_block_not_allowed",
            message="You cannot block yourself.",
        )


class UserUnavailableError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=404,
            code="user_unavailable",
            message="That user is not available.",
        )


class ConversationBlockedError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=403,
            code="conversation_blocked",
            message="Unblock this user to send messages.",
        )
