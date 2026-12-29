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


class ConversationValidationError(AppError):
    def __init__(self, field_errors: dict[str, list[str]]) -> None:
        super().__init__(
            status_code=422,
            code="validation_error",
            message="Please check the request fields.",
            field_errors=field_errors,
        )


class GroupAdminRequiredError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=403,
            code="group_admin_required",
            message="Only group Admins can perform this action.",
        )


class GroupMemberNotAllowedError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=403,
            code="group_member_not_allowed",
            message="Some selected users cannot be added to this group.",
        )


class GroupInvalidMembersError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=400,
            code="group_invalid_members",
            message="One or more selected users could not be found.",
        )


class GroupMemberLimitReachedError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=409,
            code="group_member_limit_reached",
            message="This group has reached its 100-member limit.",
        )


class GroupMemberAlreadyExistsError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=409,
            code="group_member_already_exists",
            message="One or more selected users are already members of this group.",
        )
