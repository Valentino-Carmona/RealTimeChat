from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import RateLimitedError
from app.core.rate_limit import (
    MESSAGE_DELETE_USER_RULE,
    MESSAGE_EDIT_USER_RULE,
    MESSAGE_SEARCH_USER_RULE,
    MESSAGE_SEND_USER_RULE,
    RateLimiter,
)
from app.modules.blocking.infrastructure.repository import BlockingRepository
from app.modules.conversations.application.service import ConversationsService
from app.modules.conversations.domain.entities import format_message_preview
from app.modules.messaging.application.cursor import (
    decode_message_cursor,
    encode_message_cursor,
)
from app.modules.messaging.domain.entities import (
    DELETED_MESSAGE_PLACEHOLDER,
    DeleteMessageOutcome,
    MessagePage,
    MessageRecord,
    MessageSearchResult,
)
from app.modules.messaging.domain.errors import (
    MessageModificationForbiddenError,
    MessageNotFoundError,
    MessageValidationError,
)
from app.modules.messaging.domain.validators import (
    MAX_SEARCH_QUERY_LENGTH,
    validate_message_body,
)
from app.modules.messaging.infrastructure.repository import MessagingRepository
from app.modules.realtime.domain.events import (
    ConversationSnapshotPayload,
    MessageCreatedPayload,
    MessageDeletedPayload,
    MessageEditedPayload,
    MessageItemPayload,
    PartnerPayload,
    QuotedMessagePayload,
    build_event_envelope,
)
from app.modules.realtime.domain.ports import RealtimeBroker

logger = logging.getLogger(__name__)


class MessagingService:
    def __init__(
        self,
        *,
        session: AsyncSession,
        rate_limiter: RateLimiter | None = None,
        repo: MessagingRepository | None = None,
        conversations_service: ConversationsService | None = None,
        realtime_broker: RealtimeBroker | None = None,
    ) -> None:
        self._session = session
        self._rate_limiter = rate_limiter
        self._repo = (
            repo
            if repo is not None
            else MessagingRepository(session, blocking_queries=BlockingRepository(session))
        )
        self._conversations = (
            conversations_service
            if conversations_service is not None
            else ConversationsService(session=session)
        )
        self._realtime_broker = realtime_broker

    async def list_messages(
        self,
        *,
        current_user_id: UUID,
        raw_conversation_id: str,
        limit: int = 50,
        before: str | None = None,
    ) -> MessagePage:
        visibility = await self._conversations.get_participant_visibility(
            current_user_id=current_user_id,
            raw_conversation_id=raw_conversation_id,
        )
        decoded_before = decode_message_cursor(before) if before is not None else None
        items, has_more = await self._repo.list_messages_page(
            conversation_id=visibility.conversation_id,
            limit=limit,
            before=decoded_before,
            visibility=visibility,
            viewer_id=current_user_id,
        )
        next_cursor = (
            encode_message_cursor(items[0].created_at, items[0].seq) if has_more and items else None
        )
        return MessagePage(items=items, has_more=has_more, next_cursor=next_cursor)

    async def send_message(
        self,
        *,
        current_user_id: UUID,
        current_user_display_name: str,
        raw_conversation_id: str,
        raw_body: str,
        quoted_message_id: UUID | None = None,
    ) -> MessageRecord:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"msg_send:user:{current_user_id}",
                MESSAGE_SEND_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        visibility = await self._conversations.get_participant_visibility(
            current_user_id=current_user_id,
            raw_conversation_id=raw_conversation_id,
        )
        if visibility.is_read_only:
            raise MessageModificationForbiddenError()
        conversation_id = visibility.conversation_id
        body = validate_message_body(raw_body)
        created_at = datetime.now(UTC)

        outcome = await self._repo.create_message_and_touch_conversation(
            conversation_id=conversation_id,
            sender_id=current_user_id,
            sender_display_name=current_user_display_name,
            body=body,
            created_at=created_at,
            quoted_message_id=quoted_message_id,
            sender_visibility=visibility,
        )
        record = outcome.record
        await self._session.commit()

        logger.info(
            "Message sent",
            extra={
                "event": "message_sent",
                "conversation_id": str(conversation_id),
                "message_id": str(record.id),
                "seq": record.seq,
            },
        )
        if self._realtime_broker is not None:
            try:
                participant_summaries = (
                    await self._conversations.get_participant_summaries_for_message(
                        conversation_id=conversation_id,
                        latest_message_body=record.body,
                        latest_message_sender_id=record.sender_id,
                        latest_message_created_at=record.created_at,
                    )
                )
                quoted_meta_for_ws: tuple[datetime, UUID | None] | None = None
                viewer_visibilities = {}
                if record.quoted_message is not None:
                    quoted_meta_for_ws = await self._repo.get_message_visibility_meta(
                        record.quoted_message.id
                    )
                    other_viewer_ids = [
                        viewer_id
                        for viewer_id, _ in participant_summaries
                        if viewer_id != current_user_id
                        and not (outcome.isolated_to_sender and viewer_id != current_user_id)
                    ]
                    if other_viewer_ids:
                        viewer_visibilities = (
                            await self._conversations.get_participant_visibilities(
                                conversation_id=conversation_id,
                                user_ids=other_viewer_ids,
                            )
                        )
                for viewer_id, summary in participant_summaries:
                    if outcome.isolated_to_sender and viewer_id != current_user_id:
                        continue
                    quoted_payload: QuotedMessagePayload | None = None
                    if record.quoted_message is not None:
                        is_visible = True
                        if quoted_meta_for_ws is not None:
                            quoted_created_at_for_ws, quoted_visible_only_to = quoted_meta_for_ws
                            if (
                                quoted_visible_only_to is not None
                                and quoted_visible_only_to != viewer_id
                            ):
                                is_visible = False
                            elif viewer_id != current_user_id:
                                viewer_vis = viewer_visibilities.get(viewer_id)
                                if viewer_vis is not None and viewer_vis.cleared_at is not None:
                                    cleared_seq = (
                                        viewer_vis.cleared_before_seq
                                        if viewer_vis.cleared_before_seq is not None
                                        else 0
                                    )
                                    if (quoted_created_at_for_ws, record.quoted_message.seq) <= (
                                        viewer_vis.cleared_at,
                                        cleared_seq,
                                    ):
                                        is_visible = False
                                if (
                                    is_visible
                                    and viewer_vis is not None
                                    and viewer_vis.joined_after_seq is not None
                                    and viewer_vis.joined_at is not None
                                    and (
                                        record.quoted_message.seq <= viewer_vis.joined_after_seq
                                        or quoted_created_at_for_ws < viewer_vis.joined_at
                                    )
                                ):
                                    is_visible = False
                        quoted_payload = QuotedMessagePayload(
                            id=record.quoted_message.id,
                            seq=record.quoted_message.seq,
                            sender_id=record.quoted_message.sender_id if is_visible else None,
                            sender_display_name=(
                                record.quoted_message.sender_display_name if is_visible else None
                            ),
                            body_snippet=(
                                record.quoted_message.body_snippet if is_visible else None
                            ),
                            is_deleted=record.quoted_message.is_deleted if is_visible else None,
                            is_visible_to_viewer=is_visible,
                        )
                    message_payload = MessageItemPayload(
                        id=record.id,
                        seq=record.seq,
                        conversation_id=record.conversation_id,
                        kind=record.kind,
                        system_notice_type=record.system_notice_type,
                        sender_id=record.sender_id,
                        sender_display_name=record.sender_display_name,
                        body=record.body,
                        created_at=record.created_at,
                        quoted_message=quoted_payload,
                    )
                    event = build_event_envelope(
                        "message_created",
                        MessageCreatedPayload(
                            conversation=ConversationSnapshotPayload(
                                id=summary.id,
                                type=summary.type,
                                title=summary.resolved_title,
                                partner=(
                                    None
                                    if summary.partner is None
                                    else PartnerPayload(
                                        id=summary.partner.id,
                                        display_name=summary.partner.display_name,
                                        username=summary.partner.username,
                                    )
                                ),
                                created_at=summary.created_at,
                                last_message_at=summary.last_message_at,
                                effective_activity_at=summary.resolved_effective_activity_at,
                                last_message_preview=summary.last_message_preview,
                                last_message_sender_id=summary.last_message_sender_id,
                                last_message_sender_display_name=summary.last_message_sender_display_name,
                                last_message_kind=summary.last_message_kind,
                                unread_count=summary.unread_count,
                                first_unread_seq=summary.first_unread_seq,
                                last_read_seq=summary.last_read_seq,
                                is_blocked_by_me=summary.is_blocked_by_me,
                                last_message_is_deleted=summary.last_message_is_deleted,
                                can_modify_messages=summary.can_modify_messages,
                                group_description=summary.group_description,
                                active_member_count=summary.active_member_count,
                                viewer_role=summary.viewer_role,
                            ),
                            message=message_payload,
                        ),
                    )
                    await self._realtime_broker.publish_to_user(viewer_id, event.to_dict())
            except Exception:
                logger.warning(
                    "Post-commit realtime publish failed for message_created",
                    extra={
                        "event": "realtime_publish_failed",
                        "event_type": "message_created",
                        "conversation_id": str(conversation_id),
                        "message_id": str(record.id),
                    },
                )
        return record

    async def edit_message(
        self,
        *,
        current_user_id: UUID,
        raw_conversation_id: str,
        raw_message_id: str,
        raw_body: str,
    ) -> MessageRecord:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"msg_edit:user:{current_user_id}",
                MESSAGE_EDIT_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        visibility = await self._conversations.get_participant_visibility(
            current_user_id=current_user_id,
            raw_conversation_id=raw_conversation_id,
        )
        if visibility.is_read_only:
            raise MessageModificationForbiddenError()

        try:
            message_id = UUID(raw_message_id.strip())
        except (ValueError, AttributeError) as exc:
            raise MessageNotFoundError() from exc

        outcome, recipient_ids = await self._repo.edit_message(
            conversation_id=visibility.conversation_id,
            message_id=message_id,
            viewer_id=current_user_id,
            visibility=visibility,
            raw_body=raw_body,
            server_now_utc=datetime.now(UTC),
        )
        record = outcome.record
        if not outcome.changed:
            await self._session.commit()
            return record

        await self._session.commit()

        logger.info(
            "Message edited",
            extra={
                "event": "message_edited",
                "conversation_id": str(visibility.conversation_id),
                "message_id": str(record.id),
                "seq": record.seq,
            },
        )
        if self._realtime_broker is not None and record.edited_at is not None:
            formatted_preview = format_message_preview(record.body)
            try:
                for viewer_id in recipient_ids:
                    updated_preview = (
                        formatted_preview if viewer_id in outcome.latest_for_viewer_ids else None
                    )
                    viewer_affected_reply_ids = (
                        outcome.affected_reply_ids_by_viewer.get(viewer_id, ())
                        if outcome.affected_reply_ids_by_viewer is not None
                        else outcome.affected_reply_ids
                    )
                    event = build_event_envelope(
                        "message_edited",
                        MessageEditedPayload(
                            conversation_id=record.conversation_id,
                            message_id=record.id,
                            seq=record.seq,
                            body=record.body,
                            edited_at=record.edited_at,
                            affected_reply_ids=viewer_affected_reply_ids,
                            updated_preview=updated_preview,
                        ),
                    )
                    await self._realtime_broker.publish_to_user(viewer_id, event.to_dict())
            except Exception:
                logger.warning(
                    "Post-commit realtime publish failed for message_edited",
                    extra={
                        "event": "realtime_publish_failed",
                        "event_type": "message_edited",
                        "conversation_id": str(visibility.conversation_id),
                        "message_id": str(record.id),
                    },
                )
        return record

    async def delete_message(
        self,
        *,
        current_user_id: UUID,
        raw_conversation_id: str,
        raw_message_id: str,
    ) -> DeleteMessageOutcome:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"msg_delete:user:{current_user_id}",
                MESSAGE_DELETE_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        visibility = await self._conversations.get_participant_visibility(
            current_user_id=current_user_id,
            raw_conversation_id=raw_conversation_id,
        )
        if visibility.is_read_only:
            raise MessageModificationForbiddenError()

        try:
            message_id = UUID(raw_message_id.strip())
        except (ValueError, AttributeError) as exc:
            raise MessageNotFoundError() from exc

        outcome, recipient_ids = await self._repo.delete_message(
            conversation_id=visibility.conversation_id,
            message_id=message_id,
            viewer_id=current_user_id,
            visibility=visibility,
            server_now_utc=datetime.now(UTC),
        )
        await self._session.commit()

        logger.info(
            "Message deleted",
            extra={
                "event": "message_deleted",
                "conversation_id": str(visibility.conversation_id),
                "message_id": str(outcome.message_id),
                "seq": outcome.seq,
            },
        )
        if self._realtime_broker is not None:
            try:
                for viewer_id in recipient_ids:
                    updated_preview = (
                        DELETED_MESSAGE_PLACEHOLDER
                        if viewer_id in outcome.latest_for_viewer_ids
                        else None
                    )
                    viewer_affected_reply_ids = (
                        outcome.affected_reply_ids_by_viewer.get(viewer_id, ())
                        if outcome.affected_reply_ids_by_viewer is not None
                        else outcome.affected_reply_ids
                    )
                    event = build_event_envelope(
                        "message_deleted",
                        MessageDeletedPayload(
                            conversation_id=outcome.conversation_id,
                            message_id=outcome.message_id,
                            seq=outcome.seq,
                            affected_reply_ids=viewer_affected_reply_ids,
                            updated_preview=updated_preview,
                            deleted_placeholder=DELETED_MESSAGE_PLACEHOLDER,
                        ),
                        occurred_at=outcome.deleted_at,
                    )
                    await self._realtime_broker.publish_to_user(viewer_id, event.to_dict())
            except Exception:
                logger.warning(
                    "Post-commit realtime publish failed for message_deleted",
                    extra={
                        "event": "realtime_publish_failed",
                        "event_type": "message_deleted",
                        "conversation_id": str(visibility.conversation_id),
                        "message_id": str(outcome.message_id),
                    },
                )
        return outcome

    async def search_messages(
        self,
        *,
        current_user_id: UUID,
        raw_conversation_id: str,
        raw_query: str,
    ) -> MessageSearchResult:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"msg_search:user:{current_user_id}",
                MESSAGE_SEARCH_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        visibility = await self._conversations.get_participant_visibility(
            current_user_id=current_user_id,
            raw_conversation_id=raw_conversation_id,
        )

        query = raw_query.strip()
        if not query:
            return MessageSearchResult(query="", total_matches=0, matches=[], truncated=False)
        if "\x00" in query:
            raise MessageValidationError({"q": ["Search query contains invalid characters."]})
        if len(query) > MAX_SEARCH_QUERY_LENGTH:
            raise MessageValidationError(
                {"q": [f"Search query cannot exceed {MAX_SEARCH_QUERY_LENGTH} characters."]}
            )

        result = await self._repo.search_messages(
            conversation_id=visibility.conversation_id,
            viewer_id=current_user_id,
            visibility=visibility,
            query=query,
        )
        logger.info(
            "Conversation messages searched",
            extra={
                "event": "message_search",
                "conversation_id": str(visibility.conversation_id),
                "total_matches": result.total_matches,
                "truncated": result.truncated,
            },
        )
        return result
