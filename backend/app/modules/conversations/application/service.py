from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import RateLimitedError
from app.core.rate_limit import (
    CONVERSATION_CLEAR_USER_RULE,
    CONVERSATION_HIDE_USER_RULE,
    CONVERSATION_READ_USER_RULE,
    DM_OPEN_USER_RULE,
    GROUP_CREATE_USER_RULE,
    GROUP_LEAVE_USER_RULE,
    GROUP_MEMBER_REMOVE_USER_RULE,
    GROUP_MEMBER_ROLE_USER_RULE,
    GROUP_MEMBERS_ADD_USER_RULE,
    GROUP_SIDEBAR_REMOVE_USER_RULE,
    GROUP_UPDATE_USER_RULE,
    SIDEBAR_SEARCH_USER_RULE,
    RateLimiter,
)
from app.modules.accounts.domain.entities import (
    MAX_DIRECTORY_RESULTS,
    normalize_directory_query,
)
from app.modules.accounts.infrastructure.repository import AccountsRepository
from app.modules.blocking.domain.ports import BlockingQueryPort
from app.modules.blocking.infrastructure.repository import BlockingRepository
from app.modules.conversations.domain.cursor import decode_sidebar_cursor
from app.modules.conversations.domain.entities import (
    GROUP_MAX_MEMBERS,
    AddGroupMembersResult,
    ClearConversationResult,
    CombinedSearchResult,
    ConversationPage,
    ConversationSummary,
    CreateGroupResult,
    GroupDetail,
    GroupRole,
    HideConversationResult,
    LeaveGroupResult,
    OpenDmResult,
    ParticipantVisibility,
    PartnerPresence,
    ReadStateResult,
    RemoveDepartedGroupResult,
    RemoveGroupMemberResult,
    SidebarFilter,
    UpdateGroupMemberRoleResult,
    UpdateGroupResult,
    canonical_dm_pair,
    parse_identifier,
)
from app.modules.conversations.domain.errors import (
    ConversationUnavailableError,
    ConversationValidationError,
    GroupAdminRequiredError,
    GroupInvalidMembersError,
    GroupLastAdminCannotDemoteError,
    GroupMemberAlreadyExistsError,
    GroupMemberLimitReachedError,
    GroupMemberNotActiveError,
    GroupMemberNotAllowedError,
    GroupMustLeaveBeforeRemovingError,
    GroupSelfRemoveNotAllowedError,
)
from app.modules.conversations.domain.ports import ConversationReceiptHook
from app.modules.conversations.domain.validators import (
    GROUP_MAX_PARTICIPANTS,
    GROUP_MIN_PARTICIPANTS,
    validate_group_description,
    validate_group_name,
)
from app.modules.conversations.infrastructure.repository import (
    DEFAULT_SIDEBAR_PAGE_SIZE,
    ConversationsRepository,
)
from app.modules.realtime.domain.events import (
    ConversationSnapshotPayload,
    DmClearedPayload,
    DmHiddenPayload,
    DmUnhiddenPayload,
    GroupAction,
    GroupCreatedPayload,
    GroupMemberPayload,
    GroupMembersAddedPayload,
    GroupSidebarRemovedPayload,
    GroupUpdatedPayload,
    MessageItemPayload,
    PartnerPayload,
    PartnerPresencePayload,
    ReadStateUpdatedPayload,
    build_event_envelope,
)
from app.modules.realtime.domain.ports import RealtimeBroker

logger = logging.getLogger(__name__)


class ConversationsService:
    def __init__(
        self,
        *,
        session: AsyncSession,
        rate_limiter: RateLimiter | None = None,
        repo: ConversationsRepository | None = None,
        accounts_repo: AccountsRepository | None = None,
        blocking_queries: BlockingQueryPort | None = None,
        realtime_broker: RealtimeBroker | None = None,
        receipt_hook: ConversationReceiptHook | None = None,
    ) -> None:
        self._session = session
        self._rate_limiter = rate_limiter
        self._repo = repo if repo is not None else ConversationsRepository(session)
        self._accounts_repo = (
            accounts_repo if accounts_repo is not None else AccountsRepository(session)
        )
        self._blocking_queries = (
            blocking_queries if blocking_queries is not None else BlockingRepository(session)
        )
        self._realtime_broker = realtime_broker
        self._receipt_hook = receipt_hook

    async def _publish_realtime_best_effort(
        self,
        *,
        user_id: UUID,
        event_type: str,
        conversation_id: UUID,
        payload: dict[str, object],
    ) -> None:
        if self._realtime_broker is None:
            return
        try:
            await self._realtime_broker.publish_to_user(user_id, payload)
        except Exception:
            logger.warning(
                "Post-commit realtime publish failed for %s",
                event_type,
                extra={
                    "event": "realtime_publish_failed",
                    "event_type": event_type,
                    "conversation_id": str(conversation_id),
                },
            )

    def _enrich_presence(self, summary: ConversationSummary) -> ConversationSummary:
        if summary.type != "dm" or summary.partner is None or summary.partner_presence is None:
            return summary
        if self._realtime_broker is None:
            return summary
        is_online = self._realtime_broker.is_user_online(summary.partner.id)
        if not is_online and not summary.partner_presence.is_online:
            return summary
        updated_presence = PartnerPresence(
            is_online=is_online,
            last_seen_at=None if is_online else summary.partner_presence.last_seen_at,
        )
        return ConversationSummary(
            id=summary.id,
            type=summary.type,
            partner=summary.partner,
            created_at=summary.created_at,
            last_message_at=summary.last_message_at,
            title=summary.title,
            effective_activity_at=summary.effective_activity_at,
            last_message_preview=summary.last_message_preview,
            last_message_sender_id=summary.last_message_sender_id,
            last_message_sender_display_name=summary.last_message_sender_display_name,
            last_message_kind=summary.last_message_kind,
            unread_count=summary.unread_count,
            first_unread_seq=summary.first_unread_seq,
            last_read_seq=summary.last_read_seq,
            is_hidden=summary.is_hidden,
            is_blocked_by_me=summary.is_blocked_by_me,
            last_message_is_deleted=summary.last_message_is_deleted,
            can_modify_messages=summary.can_modify_messages,
            group_description=summary.group_description,
            active_member_count=summary.active_member_count,
            viewer_role=summary.viewer_role,
            membership_status=summary.membership_status,
            partner_presence=updated_presence,
        )

    def _to_snapshot_payload(self, summary: ConversationSummary) -> ConversationSnapshotPayload:
        enriched = self._enrich_presence(summary)
        return ConversationSnapshotPayload(
            id=enriched.id,
            type=enriched.type,
            title=enriched.resolved_title,
            partner=(
                None
                if enriched.partner is None
                else PartnerPayload(
                    id=enriched.partner.id,
                    display_name=enriched.partner.display_name,
                    username=enriched.partner.username,
                )
            ),
            created_at=enriched.created_at,
            last_message_at=enriched.last_message_at,
            effective_activity_at=enriched.resolved_effective_activity_at,
            last_message_preview=enriched.last_message_preview,
            last_message_sender_id=enriched.last_message_sender_id,
            last_message_sender_display_name=enriched.last_message_sender_display_name,
            last_message_kind=enriched.last_message_kind,
            unread_count=enriched.unread_count,
            first_unread_seq=enriched.first_unread_seq,
            last_read_seq=enriched.last_read_seq,
            is_blocked_by_me=enriched.is_blocked_by_me,
            last_message_is_deleted=enriched.last_message_is_deleted,
            can_modify_messages=enriched.can_modify_messages,
            group_description=enriched.group_description,
            active_member_count=enriched.active_member_count,
            viewer_role=enriched.viewer_role,
            membership_status=enriched.membership_status,
            partner_presence=(
                None
                if enriched.partner_presence is None
                else PartnerPresencePayload(
                    is_online=enriched.partner_presence.is_online,
                    last_seen_at=enriched.partner_presence.last_seen_at,
                )
            ),
        )

    async def create_group(
        self,
        *,
        current_user_id: UUID,
        creator_display_name: str,
        raw_name: str,
        raw_description: str | None,
        raw_member_ids: list[str],
    ) -> CreateGroupResult:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"group_create:user:{current_user_id}",
                GROUP_CREATE_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        field_errors: dict[str, list[str]] = {}
        trimmed_name, name_errors = validate_group_name(raw_name)
        if name_errors:
            field_errors["name"] = name_errors

        normalized_description, desc_errors = validate_group_description(raw_description)
        if desc_errors:
            field_errors["description"] = desc_errors

        if field_errors:
            raise ConversationValidationError(field_errors)

        target_ids: list[UUID] = []
        seen_ids: set[UUID] = set()
        for raw_id in raw_member_ids:
            try:
                parsed = UUID(raw_id.strip())
            except (ValueError, AttributeError) as exc:
                raise GroupInvalidMembersError() from exc
            if parsed == current_user_id:
                raise ConversationValidationError(
                    {"member_ids": ["A group requires between 2 and 100 participants."]}
                )
            if parsed not in seen_ids:
                seen_ids.add(parsed)
                target_ids.append(parsed)

        total_participants = 1 + len(target_ids)
        if (
            total_participants < GROUP_MIN_PARTICIPANTS
            or total_participants > GROUP_MAX_PARTICIPANTS
        ):
            raise ConversationValidationError(
                {"member_ids": ["A group requires between 2 and 100 participants."]}
            )

        existing_users = await self._accounts_repo.get_users_by_ids(seen_ids)
        if len(existing_users) != len(seen_ids):
            raise GroupInvalidMembersError()

        if await self._blocking_queries.has_any_blocker_among(
            blocked_id=current_user_id,
            candidate_blocker_ids=seen_ids,
        ):
            raise GroupMemberNotAllowedError()

        now_utc = datetime.now(UTC)
        conversation_id, notice_id, notice_seq, notice_body = await self._repo.create_group(
            creator_id=current_user_id,
            creator_display_name=creator_display_name,
            target_member_ids=target_ids,
            group_name=trimmed_name,
            group_description=normalized_description,
            now_utc=now_utc,
        )
        await self._session.commit()

        summary = await self._repo.get_conversation_for_member(
            conversation_id=conversation_id,
            user_id=current_user_id,
        )
        if summary is None:
            raise ConversationUnavailableError()

        members = await self._repo.get_group_members_sorted(conversation_id=conversation_id)
        group_detail = GroupDetail(
            id=conversation_id,
            name=trimmed_name,
            description=normalized_description,
            created_at=summary.created_at,
            active_member_count=len(members),
            max_members=GROUP_MAX_MEMBERS,
            viewer_role="admin",
            members=members,
        )
        all_member_ids = [current_user_id, *target_ids]

        if self._realtime_broker is not None:
            notice_payload = MessageItemPayload(
                id=notice_id,
                seq=notice_seq,
                conversation_id=conversation_id,
                sender_id=current_user_id,
                sender_display_name=creator_display_name,
                body=notice_body,
                created_at=now_utc,
                kind="system_notice",
                system_notice_type="group_created",
            )
            for viewer_id in all_member_ids:
                viewer_role: GroupRole = "admin" if viewer_id == current_user_id else "member"
                viewer_summary = ConversationSummary(
                    id=summary.id,
                    type="group",
                    title=summary.resolved_title,
                    partner=None,
                    created_at=summary.created_at,
                    last_message_at=summary.last_message_at,
                    effective_activity_at=summary.resolved_effective_activity_at,
                    last_message_preview=notice_body,
                    last_message_sender_id=current_user_id,
                    last_message_sender_display_name=creator_display_name,
                    last_message_kind="system_notice",
                    unread_count=0,
                    first_unread_seq=None,
                    last_read_seq=None,
                    is_hidden=False,
                    is_blocked_by_me=False,
                    last_message_is_deleted=False,
                    can_modify_messages=True,
                    group_description=normalized_description,
                    active_member_count=len(members),
                    viewer_role=viewer_role,
                    membership_status="active",
                )
                event = build_event_envelope(
                    "group_created",
                    GroupCreatedPayload(
                        conversation=self._to_snapshot_payload(viewer_summary),
                        system_notice=notice_payload,
                    ),
                )
                await self._publish_realtime_best_effort(
                    user_id=viewer_id,
                    event_type="group_created",
                    conversation_id=conversation_id,
                    payload=event.to_dict(),
                )
        return CreateGroupResult(
            conversation=summary,
            group=group_detail,
            system_notice_id=notice_id,
            system_notice_seq=notice_seq,
            system_notice_body=notice_body,
            system_notice_created_at=now_utc,
            creator_display_name=creator_display_name,
            member_ids=all_member_ids,
        )

    async def add_group_members(
        self,
        *,
        current_user_id: UUID,
        actor_display_name: str,
        raw_conversation_id: str,
        raw_user_ids: list[str],
    ) -> AddGroupMembersResult:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"group_members_add:user:{current_user_id}",
                GROUP_MEMBERS_ADD_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        conversation_id = parse_identifier(raw_conversation_id)

        if not raw_user_ids:
            raise ConversationValidationError(
                {"user_ids": ["Select at least one user to add to this group."]}
            )

        target_ids: list[UUID] = []
        seen_ids: set[UUID] = set()
        for raw_id in raw_user_ids:
            try:
                parsed = UUID(raw_id.strip())
            except (ValueError, AttributeError) as exc:
                raise GroupInvalidMembersError() from exc
            if parsed not in seen_ids:
                seen_ids.add(parsed)
                target_ids.append(parsed)

        locked = await self._repo.lock_group_and_get_active_members(conversation_id=conversation_id)
        if locked is None:
            raise ConversationUnavailableError()
        group_name, group_description, created_at, current_last_message_at, active_roles = locked

        caller_role = active_roles.get(current_user_id)
        if caller_role is None:
            raise ConversationUnavailableError()
        if caller_role != "admin":
            raise GroupAdminRequiredError()

        if seen_ids & active_roles.keys():
            raise GroupMemberAlreadyExistsError()

        if len(active_roles) + len(target_ids) > GROUP_MAX_MEMBERS:
            raise GroupMemberLimitReachedError()

        existing_users = await self._accounts_repo.get_users_by_ids(seen_ids)
        if len(existing_users) != len(seen_ids):
            raise GroupInvalidMembersError()

        if await self._blocking_queries.has_any_blocker_among(
            blocked_id=current_user_id,
            candidate_blocker_ids=seen_ids,
        ):
            raise GroupMemberNotAllowedError()

        now_utc = datetime.now(UTC)
        effective_now, added_members, system_notices = await self._repo.add_group_members(
            conversation_id=conversation_id,
            actor_id=current_user_id,
            actor_display_name=actor_display_name,
            targets=list(existing_users.values()),
            created_at=created_at,
            current_last_message_at=current_last_message_at,
            now_utc=now_utc,
        )
        await self._session.commit()

        members = await self._repo.get_group_members_sorted(conversation_id=conversation_id)
        active_member_ids = [member.id for member in members]
        group_detail = GroupDetail(
            id=conversation_id,
            name=group_name,
            description=group_description,
            created_at=created_at,
            active_member_count=len(members),
            max_members=GROUP_MAX_MEMBERS,
            viewer_role="admin",
            members=members,
        )

        if self._realtime_broker is not None:
            added_payloads = [
                GroupMemberPayload(
                    id=member.id,
                    display_name=member.display_name,
                    username=member.username,
                    role=member.role,
                    joined_at=member.joined_at,
                )
                for member in added_members
            ]
            notice_payloads = [
                MessageItemPayload(
                    id=n_id,
                    seq=n_seq,
                    conversation_id=conversation_id,
                    sender_id=current_user_id,
                    sender_display_name=actor_display_name,
                    body=n_body,
                    created_at=n_created_at,
                    kind="system_notice",
                    system_notice_type="member_added",
                )
                for n_id, n_seq, n_body, n_created_at, _ in system_notices
            ]
            summaries_by_user = await self._repo.get_conversations_for_members(
                conversation_id=conversation_id,
                user_ids=active_member_ids,
            )
            for viewer_id in active_member_ids:
                viewer_summary = summaries_by_user.get(viewer_id)
                if viewer_summary is None:
                    continue
                event = build_event_envelope(
                    "group_members_added",
                    GroupMembersAddedPayload(
                        conversation=self._to_snapshot_payload(viewer_summary),
                        active_member_count=len(members),
                        added_members=added_payloads,
                        system_notices=notice_payloads,
                        effective_activity_at=effective_now,
                    ),
                )
                await self._publish_realtime_best_effort(
                    user_id=viewer_id,
                    event_type="group_members_added",
                    conversation_id=conversation_id,
                    payload=event.to_dict(),
                )
        return AddGroupMembersResult(
            group=group_detail,
            added_members=added_members,
            system_notices=system_notices,
            effective_activity_at=effective_now,
            active_member_ids=active_member_ids,
            actor_display_name=actor_display_name,
        )

    async def update_group(
        self,
        *,
        current_user_id: UUID,
        actor_display_name: str,
        raw_conversation_id: str,
        raw_name: str,
        raw_description: str | None,
        description_provided: bool,
    ) -> UpdateGroupResult:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"group_update:user:{current_user_id}",
                GROUP_UPDATE_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        conversation_id = parse_identifier(raw_conversation_id)
        locked = await self._repo.lock_group_and_get_active_members(conversation_id=conversation_id)
        if locked is None:
            raise ConversationUnavailableError()
        current_name, current_description, created_at, current_last_message_at, active_roles = (
            locked
        )

        caller_role = active_roles.get(current_user_id)
        if caller_role is None:
            raise ConversationUnavailableError()
        if caller_role != "admin":
            raise GroupAdminRequiredError()

        field_errors: dict[str, list[str]] = {}
        trimmed_name, name_errors = validate_group_name(raw_name)
        if name_errors:
            field_errors["name"] = name_errors

        if description_provided:
            normalized_description, desc_errors = validate_group_description(raw_description)
            if desc_errors:
                field_errors["description"] = desc_errors
        else:
            normalized_description = current_description

        if field_errors:
            raise ConversationValidationError(field_errors)

        renamed = trimmed_name != current_name
        description_changed = description_provided and (
            normalized_description != current_description
        )

        now_utc = datetime.now(UTC)
        effective_now, notice_info = await self._repo.update_group(
            conversation_id=conversation_id,
            actor_id=current_user_id,
            actor_display_name=actor_display_name,
            new_name=trimmed_name,
            new_description=normalized_description,
            renamed=renamed,
            description_changed=description_changed,
            created_at=created_at,
            current_last_message_at=current_last_message_at,
            now_utc=now_utc,
        )
        await self._session.commit()

        members = await self._repo.get_group_members_sorted(conversation_id=conversation_id)
        active_member_ids = [member.id for member in members]
        group_detail = GroupDetail(
            id=conversation_id,
            name=trimmed_name,
            description=normalized_description,
            created_at=created_at,
            active_member_count=len(members),
            max_members=GROUP_MAX_MEMBERS,
            viewer_role="admin",
            members=members,
        )

        if (renamed or description_changed) and self._realtime_broker is not None:
            action: GroupAction = "renamed" if renamed else "description_updated"
            notice_payload = (
                None
                if notice_info is None
                else MessageItemPayload(
                    id=notice_info[0],
                    seq=notice_info[1],
                    conversation_id=conversation_id,
                    sender_id=current_user_id,
                    sender_display_name=actor_display_name,
                    body=notice_info[2],
                    created_at=notice_info[3],
                    kind="system_notice",
                    system_notice_type="group_renamed",
                )
            )
            event = build_event_envelope(
                "group_updated",
                GroupUpdatedPayload(
                    conversation_id=conversation_id,
                    action=action,
                    group_name=trimmed_name,
                    group_description=normalized_description,
                    read_only_for_viewer=False,
                    system_notice=notice_payload,
                    effective_activity_at=effective_now,
                    affected_user_ids=[current_user_id],
                ),
            )
            event_dict = event.to_dict()
            for viewer_id in active_member_ids:
                await self._publish_realtime_best_effort(
                    user_id=viewer_id,
                    event_type="group_updated",
                    conversation_id=conversation_id,
                    payload=event_dict,
                )

        return UpdateGroupResult(
            group=group_detail,
            renamed=renamed,
            description_changed=description_changed,
            effective_activity_at=effective_now,
            active_member_ids=active_member_ids,
            system_notice_id=None if notice_info is None else notice_info[0],
            system_notice_seq=None if notice_info is None else notice_info[1],
            system_notice_body=None if notice_info is None else notice_info[2],
            system_notice_created_at=None if notice_info is None else notice_info[3],
            actor_display_name=None if notice_info is None else actor_display_name,
        )

    async def remove_group_member(
        self,
        *,
        current_user_id: UUID,
        actor_display_name: str,
        raw_conversation_id: str,
        raw_member_user_id: str,
    ) -> RemoveGroupMemberResult:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"group_member_remove:user:{current_user_id}",
                GROUP_MEMBER_REMOVE_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        conversation_id = parse_identifier(raw_conversation_id)
        try:
            target_user_id = UUID(raw_member_user_id.strip())
        except (ValueError, AttributeError) as exc:
            raise GroupMemberNotActiveError() from exc

        if target_user_id == current_user_id:
            raise GroupSelfRemoveNotAllowedError()

        locked = await self._repo.lock_group_and_get_active_members(conversation_id=conversation_id)
        if locked is None:
            raise ConversationUnavailableError()
        group_name, group_description, created_at, current_last_message_at, active_roles = locked

        caller_role = active_roles.get(current_user_id)
        if caller_role is None:
            raise ConversationUnavailableError()
        if caller_role != "admin":
            raise GroupAdminRequiredError()

        if target_user_id not in active_roles:
            raise GroupMemberNotActiveError()

        users = await self._accounts_repo.get_users_by_ids({target_user_id})
        target_user = users.get(target_user_id)
        if target_user is None:
            raise GroupMemberNotActiveError()

        now_utc = datetime.now(UTC)
        effective_now, notice_id, notice_seq, notice_body = await self._repo.remove_group_member(
            conversation_id=conversation_id,
            actor_id=current_user_id,
            actor_display_name=actor_display_name,
            target_id=target_user_id,
            target_display_name=target_user.display_name,
            group_name=group_name,
            created_at=created_at,
            current_last_message_at=current_last_message_at,
            now_utc=now_utc,
        )
        members = await self._repo.get_group_members_sorted(conversation_id=conversation_id)
        remaining_active_ids = [member.id for member in members]
        remaining_roles: dict[UUID, GroupRole] = {member.id: member.role for member in members}
        group_detail = GroupDetail(
            id=conversation_id,
            name=group_name,
            description=group_description,
            created_at=created_at,
            active_member_count=len(members),
            max_members=GROUP_MAX_MEMBERS,
            viewer_role="admin",
            members=members,
        )
        removed_summary = await self._repo.get_conversation_for_member(
            conversation_id=conversation_id,
            user_id=target_user_id,
        )
        if removed_summary is None:
            raise ConversationUnavailableError()
        await self._session.commit()

        if self._realtime_broker is not None:
            notice_payload = MessageItemPayload(
                id=notice_id,
                seq=notice_seq,
                conversation_id=conversation_id,
                sender_id=current_user_id,
                sender_display_name=actor_display_name,
                body=notice_body,
                created_at=effective_now,
                kind="system_notice",
                system_notice_type="member_removed",
            )
            for viewer_id in remaining_active_ids:
                event = build_event_envelope(
                    "group_updated",
                    GroupUpdatedPayload(
                        conversation_id=conversation_id,
                        action="member_removed",
                        group_name=group_name,
                        group_description=group_description,
                        read_only_for_viewer=False,
                        active_member_count=len(members),
                        viewer_role=remaining_roles[viewer_id],
                        membership_status="active",
                        system_notice=notice_payload,
                        effective_activity_at=effective_now,
                        affected_user_ids=[target_user_id],
                    ),
                )
                await self._publish_realtime_best_effort(
                    user_id=viewer_id,
                    event_type="group_updated",
                    conversation_id=conversation_id,
                    payload=event.to_dict(),
                )
            removed_event = build_event_envelope(
                "group_updated",
                GroupUpdatedPayload(
                    conversation_id=conversation_id,
                    action="member_removed",
                    group_name=group_name,
                    group_description=None,
                    read_only_for_viewer=True,
                    active_member_count=None,
                    viewer_role=None,
                    membership_status="removed",
                    system_notice=notice_payload,
                    effective_activity_at=effective_now,
                    affected_user_ids=[target_user_id],
                ),
            )
            await self._publish_realtime_best_effort(
                user_id=target_user_id,
                event_type="group_updated",
                conversation_id=conversation_id,
                payload=removed_event.to_dict(),
            )
        if self._receipt_hook is not None:
            try:
                await self._receipt_hook.on_member_departed(
                    conversation_id=conversation_id,
                    departed_user_id=target_user_id,
                )
            except Exception:
                logger.warning(
                    "Post-commit receipt hook failed for remove_group_member",
                    extra={
                        "event": "receipt_hook_failed",
                        "conversation_id": str(conversation_id),
                        "departed_user_id": str(target_user_id),
                    },
                )
        return RemoveGroupMemberResult(
            group=group_detail,
            removed_user_id=target_user_id,
            effective_activity_at=effective_now,
            remaining_active_member_ids=remaining_active_ids,
            removed_user_summary=removed_summary,
            system_notice_id=notice_id,
            system_notice_seq=notice_seq,
            system_notice_body=notice_body,
            system_notice_created_at=effective_now,
            actor_display_name=actor_display_name,
        )

    async def remove_departed_group_from_sidebar(
        self,
        *,
        current_user_id: UUID,
        raw_conversation_id: str,
    ) -> RemoveDepartedGroupResult:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"group_sidebar_remove:user:{current_user_id}",
                GROUP_SIDEBAR_REMOVE_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        conversation_id = parse_identifier(raw_conversation_id)
        locked = await self._repo.lock_group_and_get_active_members(conversation_id=conversation_id)
        if locked is None:
            raise ConversationUnavailableError()

        member_state = await self._repo.get_group_member_leave_state(
            conversation_id=conversation_id,
            user_id=current_user_id,
        )
        if member_state is None or member_state[1] is not None:
            raise ConversationUnavailableError()
        if member_state[0] == "active":
            raise GroupMustLeaveBeforeRemovingError()

        now_utc = datetime.now(UTC)
        await self._repo.remove_departed_group_from_sidebar(
            conversation_id=conversation_id,
            caller_id=current_user_id,
            now_utc=now_utc,
        )
        await self._session.commit()

        if self._realtime_broker is not None:
            event = build_event_envelope(
                "group_sidebar_removed",
                GroupSidebarRemovedPayload(conversation_id=conversation_id),
            )
            await self._publish_realtime_best_effort(
                user_id=current_user_id,
                event_type="group_sidebar_removed",
                conversation_id=conversation_id,
                payload=event.to_dict(),
            )

        return RemoveDepartedGroupResult(conversation_id=conversation_id, removed=True)

    async def leave_group(
        self,
        *,
        current_user_id: UUID,
        actor_display_name: str,
        raw_conversation_id: str,
    ) -> LeaveGroupResult:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"group_leave:user:{current_user_id}",
                GROUP_LEAVE_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        conversation_id = parse_identifier(raw_conversation_id)
        locked = await self._repo.lock_group_and_get_active_members(conversation_id=conversation_id)
        if locked is None:
            raise ConversationUnavailableError()
        group_name, group_description, created_at, current_last_message_at, active_roles = locked

        caller_role = active_roles.get(current_user_id)
        if caller_role is None:
            leave_state = await self._repo.get_group_member_leave_state(
                conversation_id=conversation_id,
                user_id=current_user_id,
            )
            if leave_state is None or leave_state[1] is not None:
                raise ConversationUnavailableError()
            raise GroupMemberNotActiveError("You are no longer an active member of this group.")

        now_utc = datetime.now(UTC)
        (
            effective_now,
            left_notice_id,
            left_notice_seq,
            left_notice_body,
            promoted_user_id,
            promoted_display_name,
            promoted_notice_id,
            promoted_notice_seq,
            promoted_notice_body,
        ) = await self._repo.leave_group(
            conversation_id=conversation_id,
            caller_id=current_user_id,
            caller_display_name=actor_display_name,
            caller_was_admin=caller_role == "admin",
            group_name=group_name,
            created_at=created_at,
            current_last_message_at=current_last_message_at,
            now_utc=now_utc,
        )
        members = await self._repo.get_group_members_sorted(conversation_id=conversation_id)
        remaining_active_ids = [member.id for member in members]
        remaining_roles_after: dict[UUID, GroupRole] = {
            member.id: member.role for member in members
        }
        departed_summary = await self._repo.get_conversation_for_member(
            conversation_id=conversation_id,
            user_id=current_user_id,
        )
        if departed_summary is None:
            raise ConversationUnavailableError()
        await self._session.commit()

        if self._realtime_broker is not None:
            left_notice_payload = MessageItemPayload(
                id=left_notice_id,
                seq=left_notice_seq,
                conversation_id=conversation_id,
                sender_id=current_user_id,
                sender_display_name=actor_display_name,
                body=left_notice_body,
                created_at=effective_now,
                kind="system_notice",
                system_notice_type="member_left",
            )
            # 1. Notify leaver with read_only_for_viewer=True (never exposing promotion)
            leaver_event = build_event_envelope(
                "group_updated",
                GroupUpdatedPayload(
                    conversation_id=conversation_id,
                    action="member_left",
                    group_name=group_name,
                    group_description=None,
                    read_only_for_viewer=True,
                    active_member_count=None,
                    viewer_role=None,
                    membership_status="left",
                    system_notice=left_notice_payload,
                    effective_activity_at=effective_now,
                    affected_user_ids=[current_user_id],
                ),
            )
            await self._publish_realtime_best_effort(
                user_id=current_user_id,
                event_type="group_updated",
                conversation_id=conversation_id,
                payload=leaver_event.to_dict(),
            )
            # 2. Notify remaining active members of member_left
            for viewer_id in remaining_active_ids:
                role_at_leave: GroupRole = (
                    "member"
                    if promoted_user_id is not None and viewer_id == promoted_user_id
                    else remaining_roles_after[viewer_id]
                )
                event = build_event_envelope(
                    "group_updated",
                    GroupUpdatedPayload(
                        conversation_id=conversation_id,
                        action="member_left",
                        group_name=group_name,
                        group_description=group_description,
                        read_only_for_viewer=False,
                        active_member_count=len(members),
                        viewer_role=role_at_leave,
                        membership_status="active",
                        system_notice=left_notice_payload,
                        effective_activity_at=effective_now,
                        affected_user_ids=[current_user_id],
                    ),
                )
                await self._publish_realtime_best_effort(
                    user_id=viewer_id,
                    event_type="group_updated",
                    conversation_id=conversation_id,
                    payload=event.to_dict(),
                )
            # 3. Notify remaining active members of automatic Admin promotion if it occurred
            if (
                promoted_user_id is not None
                and promoted_display_name is not None
                and promoted_notice_id is not None
                and promoted_notice_seq is not None
                and promoted_notice_body is not None
            ):
                promo_notice_payload = MessageItemPayload(
                    id=promoted_notice_id,
                    seq=promoted_notice_seq,
                    conversation_id=conversation_id,
                    sender_id=promoted_user_id,
                    sender_display_name=promoted_display_name,
                    body=promoted_notice_body,
                    created_at=effective_now,
                    kind="system_notice",
                    system_notice_type="member_promoted",
                )
                for viewer_id in remaining_active_ids:
                    promo_event = build_event_envelope(
                        "group_updated",
                        GroupUpdatedPayload(
                            conversation_id=conversation_id,
                            action="role_promoted",
                            group_name=group_name,
                            group_description=group_description,
                            read_only_for_viewer=False,
                            active_member_count=len(members),
                            viewer_role=remaining_roles_after[viewer_id],
                            membership_status="active",
                            system_notice=promo_notice_payload,
                            effective_activity_at=effective_now,
                            affected_user_ids=[promoted_user_id],
                        ),
                    )
                    await self._publish_realtime_best_effort(
                        user_id=viewer_id,
                        event_type="group_updated",
                        conversation_id=conversation_id,
                        payload=promo_event.to_dict(),
                    )

        if self._receipt_hook is not None:
            try:
                await self._receipt_hook.on_member_departed(
                    conversation_id=conversation_id,
                    departed_user_id=current_user_id,
                )
            except Exception:
                logger.warning(
                    "Post-commit receipt hook failed for leave_group",
                    extra={
                        "event": "receipt_hook_failed",
                        "conversation_id": str(conversation_id),
                        "departed_user_id": str(current_user_id),
                    },
                )

        return LeaveGroupResult(
            departed_summary=departed_summary,
            left_notice_id=left_notice_id,
            left_notice_seq=left_notice_seq,
            left_notice_body=left_notice_body,
            left_notice_created_at=effective_now,
            effective_activity_at=effective_now,
            remaining_active_member_ids=remaining_active_ids,
            remaining_active_member_count=len(members),
            promoted_user_id=promoted_user_id,
            promoted_display_name=promoted_display_name,
            promoted_notice_id=promoted_notice_id,
            promoted_notice_seq=promoted_notice_seq,
            promoted_notice_body=promoted_notice_body,
            promoted_notice_created_at=None if promoted_notice_id is None else effective_now,
            leaver_display_name=actor_display_name,
        )

    async def update_group_member_role(
        self,
        *,
        current_user_id: UUID,
        actor_display_name: str,
        raw_conversation_id: str,
        raw_member_user_id: str,
        new_role: GroupRole,
    ) -> UpdateGroupMemberRoleResult:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"group_member_role:user:{current_user_id}",
                GROUP_MEMBER_ROLE_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        conversation_id = parse_identifier(raw_conversation_id)
        target_user_id = parse_identifier(raw_member_user_id)

        locked = await self._repo.lock_group_and_get_active_members(conversation_id=conversation_id)
        if locked is None:
            raise ConversationUnavailableError()
        group_name, group_description, created_at, current_last_message_at, active_roles = locked

        caller_role = active_roles.get(current_user_id)
        if caller_role is None:
            raise ConversationUnavailableError()
        if caller_role != "admin":
            raise GroupAdminRequiredError()

        target_current_role = active_roles.get(target_user_id)
        if target_current_role is None:
            raise GroupMemberNotActiveError()

        # Idempotent no-op when target already holds requested role
        if target_current_role == new_role:
            members = await self._repo.get_group_members_sorted(conversation_id=conversation_id)
            target_entry = next((m for m in members if m.id == target_user_id), None)
            if target_entry is None:
                raise GroupMemberNotActiveError()
            group_detail = GroupDetail(
                id=conversation_id,
                name=group_name,
                description=group_description,
                created_at=created_at,
                active_member_count=len(members),
                max_members=GROUP_MAX_MEMBERS,
                viewer_role=caller_role,
                members=members,
            )
            baseline_ts = (
                current_last_message_at if current_last_message_at is not None else created_at
            )
            return UpdateGroupMemberRoleResult(
                group=group_detail,
                member=target_entry,
                changed=False,
                effective_activity_at=baseline_ts,
                active_member_ids=[m.id for m in members],
                system_notice_id=None,
                system_notice_seq=None,
                system_notice_type=None,
                system_notice_body=None,
                system_notice_created_at=None,
                actor_display_name=actor_display_name,
            )

        # Sole remaining Admin cannot self-demote
        if (
            target_user_id == current_user_id
            and new_role == "member"
            and sum(1 for r in active_roles.values() if r == "admin") <= 1
        ):
            raise GroupLastAdminCannotDemoteError()

        target_users = await self._accounts_repo.get_users_by_ids({target_user_id})
        target_user = target_users.get(target_user_id)
        if target_user is None:
            raise GroupMemberNotActiveError()

        now_utc = datetime.now(UTC)
        (
            effective_now,
            notice_id,
            notice_seq,
            notice_type,
            notice_body,
        ) = await self._repo.update_group_member_role(
            conversation_id=conversation_id,
            actor_id=current_user_id,
            actor_display_name=actor_display_name,
            target_id=target_user_id,
            target_display_name=target_user.display_name,
            new_role=new_role,
            created_at=created_at,
            current_last_message_at=current_last_message_at,
            now_utc=now_utc,
        )
        members = await self._repo.get_group_members_sorted(conversation_id=conversation_id)
        roles_after: dict[UUID, GroupRole] = {m.id: m.role for m in members}
        active_member_ids = [m.id for m in members]
        target_entry = next((m for m in members if m.id == target_user_id), None)
        if target_entry is None:
            raise GroupMemberNotActiveError()
        await self._session.commit()

        viewer_role_after: GroupRole = roles_after.get(current_user_id, "member")
        group_detail = GroupDetail(
            id=conversation_id,
            name=group_name,
            description=group_description,
            created_at=created_at,
            active_member_count=len(members),
            max_members=GROUP_MAX_MEMBERS,
            viewer_role=viewer_role_after,
            members=members,
        )

        if self._realtime_broker is not None:
            action: Literal["role_promoted", "role_demoted"] = (
                "role_promoted" if new_role == "admin" else "role_demoted"
            )
            notice_payload = MessageItemPayload(
                id=notice_id,
                seq=notice_seq,
                conversation_id=conversation_id,
                sender_id=current_user_id,
                sender_display_name=actor_display_name,
                body=notice_body,
                created_at=effective_now,
                kind="system_notice",
                system_notice_type=notice_type,
            )
            for viewer_id in active_member_ids:
                event = build_event_envelope(
                    "group_updated",
                    GroupUpdatedPayload(
                        conversation_id=conversation_id,
                        action=action,
                        group_name=group_name,
                        group_description=group_description,
                        read_only_for_viewer=False,
                        active_member_count=len(members),
                        viewer_role=roles_after[viewer_id],
                        membership_status="active",
                        system_notice=notice_payload,
                        effective_activity_at=effective_now,
                        affected_user_ids=[target_user_id],
                    ),
                )
                await self._publish_realtime_best_effort(
                    user_id=viewer_id,
                    event_type="group_updated",
                    conversation_id=conversation_id,
                    payload=event.to_dict(),
                )
        return UpdateGroupMemberRoleResult(
            group=group_detail,
            member=target_entry,
            changed=True,
            effective_activity_at=effective_now,
            active_member_ids=active_member_ids,
            system_notice_id=notice_id,
            system_notice_seq=notice_seq,
            system_notice_type=notice_type,
            system_notice_body=notice_body,
            system_notice_created_at=effective_now,
            actor_display_name=actor_display_name,
        )

    async def list_visible_dms(
        self,
        *,
        current_user_id: UUID,
        sidebar_filter: SidebarFilter = "all",
        limit: int = DEFAULT_SIDEBAR_PAGE_SIZE,
        cursor: str | None = None,
    ) -> ConversationPage:
        decoded_cursor = decode_sidebar_cursor(cursor) if cursor is not None else None
        page = await self._repo.list_visible_dms(
            user_id=current_user_id,
            sidebar_filter=sidebar_filter,
            limit=limit,
            cursor=decoded_cursor,
        )
        return ConversationPage(
            items=[self._enrich_presence(item) for item in page.items],
            has_more=page.has_more,
            next_cursor=page.next_cursor,
        )

    async def open_or_create_dm(
        self,
        *,
        current_user_id: UUID,
        raw_recipient_id: str,
    ) -> OpenDmResult:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"dm_open:user:{current_user_id}",
                DM_OPEN_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        recipient_id = parse_identifier(raw_recipient_id)
        low_id, high_id = canonical_dm_pair(current_user_id, recipient_id)

        users = await self._accounts_repo.get_users_by_ids({recipient_id})
        if recipient_id not in users:
            raise ConversationUnavailableError()

        now_utc = datetime.now(UTC)
        conversation_id, created, unhidden = await self._repo.get_or_create_dm(
            caller_id=current_user_id,
            partner_id=recipient_id,
            low_id=low_id,
            high_id=high_id,
            now_utc=now_utc,
        )
        await self._session.commit()

        summary = await self._repo.get_conversation_for_member(
            conversation_id=conversation_id,
            user_id=current_user_id,
        )
        if summary is None:
            raise ConversationUnavailableError()
        summary = self._enrich_presence(summary)

        if unhidden and self._realtime_broker is not None:
            event = build_event_envelope(
                "dm_unhidden",
                DmUnhiddenPayload(
                    conversation=self._to_snapshot_payload(summary),
                ),
            )
            await self._publish_realtime_best_effort(
                user_id=current_user_id,
                event_type="dm_unhidden",
                conversation_id=summary.id,
                payload=event.to_dict(),
            )
        return OpenDmResult(conversation=summary, created=created, unhidden=unhidden)

    async def get_conversation(
        self,
        *,
        current_user_id: UUID,
        raw_conversation_id: str,
    ) -> ConversationSummary:
        conversation_id = parse_identifier(raw_conversation_id)
        summary = await self._repo.get_conversation_for_member(
            conversation_id=conversation_id,
            user_id=current_user_id,
        )
        if summary is None:
            raise ConversationUnavailableError()
        return self._enrich_presence(summary)

    async def get_group_detail(
        self,
        *,
        current_user_id: UUID,
        raw_conversation_id: str,
    ) -> GroupDetail:
        conversation_id = parse_identifier(raw_conversation_id)
        detail = await self._repo.get_group_detail(
            conversation_id=conversation_id,
            user_id=current_user_id,
        )
        if detail is None:
            raise ConversationUnavailableError()
        return detail

    async def require_participant(
        self,
        *,
        current_user_id: UUID,
        raw_conversation_id: str,
    ) -> UUID:
        conversation_id = parse_identifier(raw_conversation_id)
        if not await self._repo.is_member(
            conversation_id=conversation_id,
            user_id=current_user_id,
        ):
            raise ConversationUnavailableError()
        return conversation_id

    async def get_participant_visibilities(
        self,
        *,
        conversation_id: UUID,
        user_ids: list[UUID],
    ) -> dict[UUID, ParticipantVisibility]:
        return await self._repo.get_participant_visibilities(
            conversation_id=conversation_id,
            user_ids=user_ids,
        )

    async def get_participant_visibility(
        self,
        *,
        current_user_id: UUID,
        raw_conversation_id: str,
    ) -> ParticipantVisibility:
        conversation_id = parse_identifier(raw_conversation_id)
        visibility = await self._repo.get_participant_visibility(
            conversation_id=conversation_id,
            user_id=current_user_id,
        )
        if visibility is None:
            raise ConversationUnavailableError()
        return visibility

    async def hide_conversation(
        self,
        *,
        current_user_id: UUID,
        raw_conversation_id: str,
    ) -> HideConversationResult:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"conv_hide:user:{current_user_id}",
                CONVERSATION_HIDE_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        conversation_id = parse_identifier(raw_conversation_id)
        result = await self._repo.hide_conversation(
            conversation_id=conversation_id,
            user_id=current_user_id,
        )
        if result is None:
            raise ConversationUnavailableError()

        await self._session.commit()

        if result.changed and self._realtime_broker is not None:
            event = build_event_envelope(
                "dm_hidden",
                DmHiddenPayload(conversation_id=result.conversation_id),
            )
            await self._publish_realtime_best_effort(
                user_id=current_user_id,
                event_type="dm_hidden",
                conversation_id=result.conversation_id,
                payload=event.to_dict(),
            )
        return result

    async def clear_conversation(
        self,
        *,
        current_user_id: UUID,
        raw_conversation_id: str,
    ) -> ClearConversationResult:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"conv_clear:user:{current_user_id}",
                CONVERSATION_CLEAR_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        conversation_id = parse_identifier(raw_conversation_id)
        now_utc = datetime.now(UTC)
        result = await self._repo.clear_conversation(
            conversation_id=conversation_id,
            user_id=current_user_id,
            now_utc=now_utc,
        )
        if result is None:
            raise ConversationUnavailableError()

        await self._session.commit()

        if self._realtime_broker is not None:
            event = build_event_envelope(
                "dm_cleared",
                DmClearedPayload(
                    conversation_id=result.conversation_id,
                    cleared_at=result.cleared_at,
                    cleared_before_seq=result.cleared_before_seq,
                    last_read_seq=result.last_read_seq,
                    unread_count=result.unread_count,
                ),
            )
            await self._publish_realtime_best_effort(
                user_id=current_user_id,
                event_type="dm_cleared",
                conversation_id=result.conversation_id,
                payload=event.to_dict(),
            )
        return result

    async def get_participant_summaries_for_message(
        self,
        *,
        conversation_id: UUID,
        latest_message_body: str,
        latest_message_sender_id: UUID,
        latest_message_created_at: datetime,
    ) -> list[tuple[UUID, ConversationSummary]]:
        return await self._repo.get_participant_summaries_for_message(
            conversation_id=conversation_id,
            latest_message_body=latest_message_body,
            latest_message_sender_id=latest_message_sender_id,
            latest_message_created_at=latest_message_created_at,
        )

    async def mark_conversation_read(
        self,
        *,
        current_user_id: UUID,
        raw_conversation_id: str,
        requested_seq: int | None,
    ) -> ReadStateResult:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"conv_read:user:{current_user_id}",
                CONVERSATION_READ_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        conversation_id = parse_identifier(raw_conversation_id)
        now_utc = datetime.now(UTC)
        result = await self._repo.mark_conversation_read(
            conversation_id=conversation_id,
            user_id=current_user_id,
            requested_seq=requested_seq,
            now_utc=now_utc,
        )
        if result is None:
            raise ConversationUnavailableError()

        await self._session.commit()

        if result.advanced and self._realtime_broker is not None:
            event = build_event_envelope(
                "read_state_updated",
                ReadStateUpdatedPayload(
                    conversation_id=result.conversation_id,
                    last_read_seq=result.last_read_seq,
                    unread_count=result.unread_count,
                    first_unread_seq=result.first_unread_seq,
                    last_read_at=result.last_read_at,
                ),
            )
            await self._publish_realtime_best_effort(
                user_id=current_user_id,
                event_type="read_state_updated",
                conversation_id=result.conversation_id,
                payload=event.to_dict(),
            )
        if result.advanced and self._receipt_hook is not None and result.last_read_seq is not None:
            try:
                await self._receipt_hook.on_conversation_read(
                    conversation_id=result.conversation_id,
                    reader_id=current_user_id,
                    last_read_seq=result.last_read_seq,
                )
            except Exception:
                logger.warning(
                    "Post-commit receipt hook failed for mark_conversation_read",
                    extra={
                        "event": "receipt_hook_failed",
                        "conversation_id": str(result.conversation_id),
                    },
                )
        return result

    async def search_combined(
        self,
        *,
        current_user_id: UUID,
        raw_query: str,
    ) -> CombinedSearchResult:
        if self._rate_limiter is not None:
            decision = self._rate_limiter.check(
                f"sidebar_search:user:{current_user_id}",
                SIDEBAR_SEARCH_USER_RULE,
            )
            if not decision.allowed:
                raise RateLimitedError(decision.retry_after_seconds)

        normalized = normalize_directory_query(raw_query)
        if normalized is None:
            return CombinedSearchResult(conversations=[], users=[])

        result = await self._repo.search_combined(
            user_id=current_user_id,
            normalized=normalized,
            limit=MAX_DIRECTORY_RESULTS,
        )
        return CombinedSearchResult(
            conversations=[self._enrich_presence(item) for item in result.conversations],
            users=result.users,
        )
