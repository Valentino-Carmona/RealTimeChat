"""add group_membership_intervals and governance departure columns

Revision ID: 0012_groups_gov_departures
Revises: 0011_groups_creation_membership
Create Date: 2026-12-29 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0012_groups_gov_departures"
down_revision: str | None = "0011_groups_creation_membership"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Sequence and conversation_members extensions
    op.execute("CREATE SEQUENCE IF NOT EXISTS conversation_members_joined_order_seq START 1")

    op.add_column(
        "conversation_members",
        sa.Column("joined_order_seq", sa.BigInteger(), nullable=True),
    )
    op.add_column(
        "conversation_members",
        sa.Column("departed_group_name_snapshot", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "conversation_members",
        sa.Column("departed_last_activity_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "conversation_members",
        sa.Column("sidebar_removed_at", sa.DateTime(timezone=True), nullable=True),
    )

    # Backfill joined_order_seq deterministically for existing rows
    op.execute(
        """
        WITH ordered AS (
            SELECT conversation_id,
                   user_id,
                   nextval('conversation_members_joined_order_seq') AS seq_val
            FROM (
                SELECT conversation_id, user_id
                FROM conversation_members
                ORDER BY joined_at ASC, conversation_id ASC, user_id ASC
            ) s
        )
        UPDATE conversation_members cm
        SET joined_order_seq = ordered.seq_val
        FROM ordered
        WHERE cm.conversation_id = ordered.conversation_id
          AND cm.user_id = ordered.user_id
          AND cm.joined_order_seq IS NULL
        """
    )
    op.alter_column(
        "conversation_members",
        "joined_order_seq",
        existing_type=sa.BigInteger(),
        nullable=False,
        server_default=sa.text("nextval('conversation_members_joined_order_seq')"),
    )

    op.drop_constraint(
        "ck_conversation_members_last_read_after_join",
        "conversation_members",
        type_="check",
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_joined_order_seq_pos
        CHECK (joined_order_seq > 0)
        NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_departed_snapshot_status
        CHECK (
            (status = 'active'
             AND departed_group_name_snapshot IS NULL
             AND departed_last_activity_at IS NULL
             AND sidebar_removed_at IS NULL)
            OR (status IN ('left', 'removed'))
        )
        NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_sidebar_removed_after_left
        CHECK (
            sidebar_removed_at IS NULL
            OR (left_at IS NOT NULL AND sidebar_removed_at >= left_at)
        )
        NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_departed_activity_after_join
        CHECK (departed_last_activity_at IS NULL OR departed_last_activity_at >= joined_at)
        NOT VALID
        """
    )

    # 2. New table: group_membership_intervals
    op.create_table(
        "group_membership_intervals",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("start_seq", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_seq", sa.BigInteger(), nullable=True),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_discarded", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.ForeignKeyConstraint(
            ["conversation_id", "user_id"],
            ["conversation_members.conversation_id", "conversation_members.user_id"],
            ondelete="CASCADE",
            name="fk_gmi_conversation_member",
        ),
        sa.CheckConstraint("start_seq >= 0", name="ck_gmi_start_seq_nonneg"),
        sa.CheckConstraint(
            "(end_seq IS NULL AND end_at IS NULL) "
            "OR (end_seq IS NOT NULL AND end_at IS NOT NULL "
            "AND end_seq >= start_seq AND end_at >= start_at)",
            name="ck_gmi_end_pair",
        ),
    )

    # Backfill initial open intervals for active group members only
    op.execute(
        """
        INSERT INTO group_membership_intervals
            (conversation_id, user_id, start_seq, start_at, end_seq, end_at, is_discarded)
        SELECT cm.conversation_id,
               cm.user_id,
               COALESCE(cm.joined_after_seq, 0),
               cm.joined_at,
               NULL,
               NULL,
               FALSE
        FROM conversation_members cm
        JOIN conversations c ON c.id = cm.conversation_id
        WHERE c.type = 'group'
          AND cm.status = 'active'
        """
    )

    # Backfill closed intervals for pre-existing departed/removed group members
    op.execute(
        """
        INSERT INTO group_membership_intervals
            (conversation_id, user_id, start_seq, start_at, end_seq, end_at, is_discarded)
        SELECT cm.conversation_id,
               cm.user_id,
               COALESCE(cm.joined_after_seq, 0),
               cm.joined_at,
               GREATEST(
                   COALESCE(cm.joined_after_seq, 0),
                   COALESCE(
                       (
                           SELECT MAX(m.seq)
                           FROM messages m
                           WHERE m.conversation_id = cm.conversation_id
                             AND m.created_at <= cm.left_at
                       ),
                       0
                   )
               ),
               GREATEST(cm.left_at, cm.joined_at),
               FALSE
        FROM conversation_members cm
        JOIN conversations c ON c.id = cm.conversation_id
        WHERE c.type = 'group'
          AND cm.status IN ('left', 'removed')
          AND cm.left_at IS NOT NULL
        """
    )

    # 3. Tighten ck_messages_system_notice_target
    op.drop_constraint("ck_messages_system_notice_target", "messages", type_="check")
    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT ck_messages_system_notice_target
        CHECK (
            (system_notice_type NOT IN ('member_added', 'member_removed', 'member_demoted'))
            OR (system_target_user_id IS NOT NULL)
        )
        NOT VALID
        """
    )

    with op.get_context().autocommit_block():
        op.execute(
            "ALTER TABLE conversation_members VALIDATE CONSTRAINT "
            "ck_conversation_members_joined_order_seq_pos"
        )
        op.execute(
            "ALTER TABLE conversation_members VALIDATE CONSTRAINT "
            "ck_conversation_members_departed_snapshot_status"
        )
        op.execute(
            "ALTER TABLE conversation_members VALIDATE CONSTRAINT "
            "ck_conversation_members_sidebar_removed_after_left"
        )
        op.execute(
            "ALTER TABLE conversation_members VALIDATE CONSTRAINT "
            "ck_conversation_members_departed_activity_after_join"
        )
        op.execute("ALTER TABLE messages VALIDATE CONSTRAINT ck_messages_system_notice_target")
        op.execute(
            """
            CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS uq_gmi_one_open_interval
            ON group_membership_intervals (conversation_id, user_id)
            WHERE end_seq IS NULL AND is_discarded = FALSE
            """
        )
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_gmi_conv_user_visible
            ON group_membership_intervals (conversation_id, user_id, start_seq)
            WHERE is_discarded = FALSE
            """
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_gmi_conv_user_visible")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS uq_gmi_one_open_interval")

    op.drop_constraint("ck_messages_system_notice_target", "messages", type_="check")
    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT ck_messages_system_notice_target
        CHECK ((system_notice_type <> 'member_added') OR (system_target_user_id IS NOT NULL))
        NOT VALID
        """
    )
    with op.get_context().autocommit_block():
        op.execute("ALTER TABLE messages VALIDATE CONSTRAINT ck_messages_system_notice_target")

    op.drop_table("group_membership_intervals")

    op.drop_constraint(
        "ck_conversation_members_departed_activity_after_join",
        "conversation_members",
        type_="check",
    )
    op.drop_constraint(
        "ck_conversation_members_sidebar_removed_after_left",
        "conversation_members",
        type_="check",
    )
    op.drop_constraint(
        "ck_conversation_members_departed_snapshot_status",
        "conversation_members",
        type_="check",
    )
    op.drop_constraint(
        "ck_conversation_members_joined_order_seq_pos",
        "conversation_members",
        type_="check",
    )

    op.execute(
        """
        UPDATE conversation_members
        SET last_read_at = joined_at
        WHERE last_read_at IS NOT NULL AND last_read_at < joined_at
        """
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_last_read_after_join
        CHECK (last_read_at IS NULL OR last_read_at >= joined_at)
        NOT VALID
        """
    )
    with op.get_context().autocommit_block():
        op.execute(
            "ALTER TABLE conversation_members VALIDATE CONSTRAINT "
            "ck_conversation_members_last_read_after_join"
        )

    op.drop_column("conversation_members", "sidebar_removed_at")
    op.drop_column("conversation_members", "departed_last_activity_at")
    op.drop_column("conversation_members", "departed_group_name_snapshot")
    op.drop_column("conversation_members", "joined_order_seq")
    op.execute("DROP SEQUENCE IF EXISTS conversation_members_joined_order_seq")
