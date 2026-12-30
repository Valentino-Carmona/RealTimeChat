from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.core import rate_limit
from app.modules.conversations.domain import entities as conv_entities
from app.modules.conversations.domain import errors as conv_errors
from app.modules.messaging.infrastructure.repository import is_message_row_visible_to_viewer


def test_group_governance_rate_limit_rules() -> None:
    assert (
        rate_limit.RateLimitRule(
            max_attempts=20,
            window_seconds=60,
        )
        == rate_limit.GROUP_MEMBER_REMOVE_USER_RULE
    )
    assert (
        rate_limit.RateLimitRule(
            max_attempts=20,
            window_seconds=60,
        )
        == rate_limit.GROUP_MEMBER_ROLE_USER_RULE
    )
    assert (
        rate_limit.RateLimitRule(
            max_attempts=15,
            window_seconds=60,
        )
        == rate_limit.GROUP_LEAVE_USER_RULE
    )
    assert (
        rate_limit.RateLimitRule(
            max_attempts=20,
            window_seconds=60,
        )
        == rate_limit.GROUP_SIDEBAR_REMOVE_USER_RULE
    )


def test_format_system_notice_text_all_seven_types() -> None:
    actor_id = uuid4()
    target_id = uuid4()
    fmt = conv_entities.format_system_notice_text

    # 008 types preserved
    assert fmt(notice_type="group_created", actor_display_name="Elena") == (
        "Elena created the group"
    )
    assert (
        fmt(notice_type="group_renamed", actor_display_name="Elena", new_group_name="Core")
        == "Elena renamed the group to Core"
    )
    assert (
        fmt(notice_type="member_added", actor_display_name="Elena", target_display_name="Marco")
        == "Elena added Marco"
    )

    # 009 types
    assert (
        fmt(notice_type="member_removed", actor_display_name="Elena", target_display_name="Marco")
        == "Elena removed Marco"
    )
    assert fmt(notice_type="member_left", actor_display_name="Diego") == "Diego left"
    assert (
        fmt(notice_type="member_promoted", actor_display_name="Elena", target_display_name="Lucia")
        == "Elena promoted Lucia to Admin"
    )
    assert fmt(notice_type="member_promoted", actor_display_name="Lucia") == "Lucia became Admin"
    assert (
        fmt(
            notice_type="member_demoted",
            actor_display_name="Elena",
            target_display_name="Lucia",
            actor_user_id=actor_id,
            target_user_id=target_id,
        )
        == "Elena removed Lucia as Admin"
    )
    assert (
        fmt(
            notice_type="member_demoted",
            actor_display_name="Elena",
            target_display_name="Elena",
            actor_user_id=actor_id,
            target_user_id=actor_id,
        )
        == "Elena stepped down as Admin"
    )


def test_is_message_row_visible_to_viewer_multi_interval() -> None:
    viewer_id = uuid4()
    t0 = datetime(2026, 12, 29, 10, 0, 0, tzinfo=UTC)
    t1 = t0 + timedelta(minutes=10)
    t2 = t0 + timedelta(minutes=20)
    t3 = t0 + timedelta(minutes=30)
    VisibilityInterval = conv_entities.VisibilityInterval

    # Two non-discarded intervals: (seq 0..10] and (seq 20..infinity)
    intervals = (
        VisibilityInterval(start_seq=0, start_at=t0, end_seq=10),
        VisibilityInterval(start_seq=20, start_at=t2, end_seq=None),
    )

    # First interval including departure-notice boundary (seq=10)
    assert is_message_row_visible_to_viewer(
        viewer_id=viewer_id,
        message_seq=5,
        message_created_at=t0 + timedelta(minutes=1),
        visible_only_to_user_id=None,
        cleared_at=None,
        cleared_before_seq=None,
        joined_at=None,
        joined_after_seq=None,
        visibility_intervals=intervals,
    )
    assert is_message_row_visible_to_viewer(
        viewer_id=viewer_id,
        message_seq=10,
        message_created_at=t1,
        visible_only_to_user_id=None,
        cleared_at=None,
        cleared_before_seq=None,
        joined_at=None,
        joined_after_seq=None,
        visibility_intervals=intervals,
    )

    # Absence gap (seq=11 and seq=20) excluded
    assert not is_message_row_visible_to_viewer(
        viewer_id=viewer_id,
        message_seq=11,
        message_created_at=t1 + timedelta(seconds=1),
        visible_only_to_user_id=None,
        cleared_at=None,
        cleared_before_seq=None,
        joined_at=None,
        joined_after_seq=None,
        visibility_intervals=intervals,
    )
    assert not is_message_row_visible_to_viewer(
        viewer_id=viewer_id,
        message_seq=20,
        message_created_at=t2,
        visible_only_to_user_id=None,
        cleared_at=None,
        cleared_before_seq=None,
        joined_at=None,
        joined_after_seq=None,
        visibility_intervals=intervals,
    )

    # Second open interval visible
    assert is_message_row_visible_to_viewer(
        viewer_id=viewer_id,
        message_seq=25,
        message_created_at=t3,
        visible_only_to_user_id=None,
        cleared_at=None,
        cleared_before_seq=None,
        joined_at=None,
        joined_after_seq=None,
        visibility_intervals=intervals,
    )

    # Timestamp before interval start_at excluded even if seq > start_seq
    assert not is_message_row_visible_to_viewer(
        viewer_id=viewer_id,
        message_seq=21,
        message_created_at=t2 - timedelta(seconds=1),
        visible_only_to_user_id=None,
        cleared_at=None,
        cleared_before_seq=None,
        joined_at=None,
        joined_after_seq=None,
        visibility_intervals=intervals,
    )

    # Empty intervals (all discarded) -> nothing visible
    assert not is_message_row_visible_to_viewer(
        viewer_id=viewer_id,
        message_seq=5,
        message_created_at=t0 + timedelta(minutes=1),
        visible_only_to_user_id=None,
        cleared_at=None,
        cleared_before_seq=None,
        joined_at=None,
        joined_after_seq=None,
        visibility_intervals=(),
    )


def test_governance_domain_errors() -> None:
    err_self = conv_errors.GroupSelfRemoveNotAllowedError()
    assert err_self.status_code == 400
    assert err_self.code == "group_self_remove_not_allowed"

    err_inactive = conv_errors.GroupMemberNotActiveError()
    assert err_inactive.status_code == 409
    assert err_inactive.code == "group_member_not_active"

    err_last_admin = conv_errors.GroupLastAdminCannotDemoteError()
    assert err_last_admin.status_code == 409
    assert err_last_admin.code == "group_last_admin_cannot_demote"

    err_must_leave = conv_errors.GroupMustLeaveBeforeRemovingError()
    assert err_must_leave.status_code == 409
    assert err_must_leave.code == "group_must_leave_before_removing"
