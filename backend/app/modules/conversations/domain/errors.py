from __future__ import annotations

from app.core.errors import AppError


class ConversationUnavailableError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=404,
            code="conversation_unavailable",
            message="That conversation is not available.",
        )


class SelfChatNotAllowedError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=400,
            code="self_chat_not_allowed",
            message="You cannot start a direct message with yourself.",
        )
