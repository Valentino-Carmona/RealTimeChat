"""extend conversations, conversation_members, and messages for groups

Revision ID: 0011_groups_creation_membership
Revises: 0010_qa_integrity_search
Create Date: 2026-12-29 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0011_groups_creation_membership"
down_revision: str | None = "0010_qa_integrity_search"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. conversations table extensions
    op.alter_column(
        "conversations",
        "dm_user_low_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=True,
    )
    op.alter_column(
        "conversations",
        "dm_user_high_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=True,
    )
    op.add_column("conversations", sa.Column("group_name", sa.String(length=100), nullable=True))
    op.add_column(
        "conversations", sa.Column("group_description", sa.String(length=500), nullable=True)
    )

    op.drop_constraint("ck_conversations_type_dm", "conversations", type_="check")
    op.drop_constraint("ck_conversations_dm_pair_ordered", "conversations", type_="check")
    op.execute(
        """
        ALTER TABLE conversations
        ADD CONSTRAINT ck_conversations_type_valid
        CHECK (type IN ('dm', 'group'))
        NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE conversations
        ADD CONSTRAINT ck_conversations_dm_fields
        CHECK (
            (type <> 'dm') OR (
                dm_user_low_id IS NOT NULL AND dm_user_high_id IS NOT NULL
                AND dm_user_low_id < dm_user_high_id
                AND group_name IS NULL AND group_description IS NULL
            )
        )
        NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE conversations
        ADD CONSTRAINT ck_conversations_group_fields
        CHECK (
            (type <> 'group') OR (
                dm_user_low_id IS NULL AND dm_user_high_id IS NULL
                AND group_name IS NOT NULL AND char_length(group_name) BETWEEN 1 AND 100
                AND btrim(group_name) <> ''
                AND (
                    group_description IS NULL OR (
                        char_length(group_description) BETWEEN 1 AND 500
                        AND btrim(group_description) <> ''
                    )
                )
            )
        )
        NOT VALID
        """
    )

    # 2. conversation_members table extensions
    op.add_column(
        "conversation_members",
        sa.Column("role", sa.String(length=16), nullable=False, server_default=sa.text("'member'")),
    )
    op.add_column(
        "conversation_members",
        sa.Column(
            "status", sa.String(length=16), nullable=False, server_default=sa.text("'active'")
        ),
    )
    op.add_column(
        "conversation_members",
        sa.Column("left_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "conversation_members",
        sa.Column("joined_after_seq", sa.BigInteger(), nullable=True),
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_role_valid
        CHECK (role IN ('admin', 'member'))
        NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_status_valid
        CHECK (status IN ('active', 'left', 'removed'))
        NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_left_at_status
        CHECK (
            (status = 'active' AND left_at IS NULL)
            OR (status IN ('left', 'removed') AND left_at IS NOT NULL AND left_at >= joined_at)
        )
        NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_joined_after_seq_nonneg
        CHECK (joined_after_seq IS NULL OR joined_after_seq >= 0)
        NOT VALID
        """
    )

    # 3. messages table extensions (chronological group system notices)
    op.add_column(
        "messages",
        sa.Column(
            "kind",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'user_message'"),
        ),
    )
    op.add_column(
        "messages",
        sa.Column("system_notice_type", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "messages",
        sa.Column(
            "system_target_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.add_column(
        "messages",
        sa.Column("system_new_group_name", sa.String(length=100), nullable=True),
    )
    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT ck_messages_kind_valid
        CHECK (kind IN ('user_message', 'system_notice'))
        NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT ck_messages_kind_fields
        CHECK (
            (
                kind = 'user_message' AND system_notice_type IS NULL
                AND system_target_user_id IS NULL AND system_new_group_name IS NULL
            )
            OR (
                kind = 'system_notice' AND system_notice_type IN (
                    'group_created', 'group_renamed', 'member_added', 'member_left',
                    'member_removed', 'member_promoted', 'member_demoted'
                )
                AND edited_at IS NULL AND deleted_at IS NULL
                AND quoted_message_id IS NULL AND visible_only_to_user_id IS NULL
            )
        )
        NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT ck_messages_system_notice_target
        CHECK ((system_notice_type <> 'member_added') OR (system_target_user_id IS NOT NULL))
        NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT ck_messages_system_notice_rename
        CHECK (
            (system_notice_type <> 'group_renamed') OR (
                system_new_group_name IS NOT NULL
                AND char_length(system_new_group_name) BETWEEN 1 AND 100
            )
        )
        NOT VALID
        """
    )

    with op.get_context().autocommit_block():
        op.execute("ALTER TABLE conversations VALIDATE CONSTRAINT ck_conversations_type_valid")
        op.execute("ALTER TABLE conversations VALIDATE CONSTRAINT ck_conversations_dm_fields")
        op.execute("ALTER TABLE conversations VALIDATE CONSTRAINT ck_conversations_group_fields")
        op.execute(
            "ALTER TABLE conversation_members VALIDATE CONSTRAINT "
            "ck_conversation_members_role_valid"
        )
        op.execute(
            "ALTER TABLE conversation_members VALIDATE CONSTRAINT "
            "ck_conversation_members_status_valid"
        )
        op.execute(
            "ALTER TABLE conversation_members VALIDATE CONSTRAINT "
            "ck_conversation_members_left_at_status"
        )
        op.execute(
            "ALTER TABLE conversation_members VALIDATE CONSTRAINT "
            "ck_conversation_members_joined_after_seq_nonneg"
        )
        op.execute("ALTER TABLE messages VALIDATE CONSTRAINT ck_messages_kind_valid")
        op.execute("ALTER TABLE messages VALIDATE CONSTRAINT ck_messages_kind_fields")
        op.execute("ALTER TABLE messages VALIDATE CONSTRAINT ck_messages_system_notice_target")
        op.execute("ALTER TABLE messages VALIDATE CONSTRAINT ck_messages_system_notice_rename")
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_conversations_group_name_lower_trgm
            ON conversations USING gin (lower(group_name) gin_trgm_ops)
            WHERE type = 'group'
            """
        )
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_conversation_members_active_conv
            ON conversation_members (conversation_id, user_id)
            WHERE status = 'active'
            """
        )
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_messages_system_target_user_id
            ON messages (system_target_user_id)
            WHERE system_target_user_id IS NOT NULL
            """
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_messages_system_target_user_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_conversation_members_active_conv")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_conversations_group_name_lower_trgm")

    op.execute("DELETE FROM messages WHERE kind = 'system_notice'")
    op.execute("DELETE FROM conversations WHERE type = 'group'")
    op.drop_constraint("ck_messages_system_notice_rename", "messages", type_="check")
    op.drop_constraint("ck_messages_system_notice_target", "messages", type_="check")
    op.drop_constraint("ck_messages_kind_fields", "messages", type_="check")
    op.drop_constraint("ck_messages_kind_valid", "messages", type_="check")
    op.drop_column("messages", "system_new_group_name")
    op.drop_column("messages", "system_target_user_id")
    op.drop_column("messages", "system_notice_type")
    op.drop_column("messages", "kind")

    op.drop_constraint(
        "ck_conversation_members_joined_after_seq_nonneg",
        "conversation_members",
        type_="check",
    )
    op.drop_constraint(
        "ck_conversation_members_left_at_status",
        "conversation_members",
        type_="check",
    )
    op.drop_constraint(
        "ck_conversation_members_status_valid",
        "conversation_members",
        type_="check",
    )
    op.drop_constraint(
        "ck_conversation_members_role_valid",
        "conversation_members",
        type_="check",
    )
    op.drop_column("conversation_members", "joined_after_seq")
    op.drop_column("conversation_members", "left_at")
    op.drop_column("conversation_members", "status")
    op.drop_column("conversation_members", "role")

    op.drop_constraint("ck_conversations_group_fields", "conversations", type_="check")
    op.drop_constraint("ck_conversations_dm_fields", "conversations", type_="check")
    op.drop_constraint("ck_conversations_type_valid", "conversations", type_="check")
    op.drop_column("conversations", "group_description")
    op.drop_column("conversations", "group_name")
    op.alter_column(
        "conversations",
        "dm_user_high_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=False,
    )
    op.alter_column(
        "conversations",
        "dm_user_low_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=False,
    )
    op.execute(
        """
        ALTER TABLE conversations
        ADD CONSTRAINT ck_conversations_type_dm
        CHECK (type = 'dm')
        NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE conversations
        ADD CONSTRAINT ck_conversations_dm_pair_ordered
        CHECK (dm_user_low_id < dm_user_high_id)
        NOT VALID
        """
    )
    with op.get_context().autocommit_block():
        op.execute("ALTER TABLE conversations VALIDATE CONSTRAINT ck_conversations_type_dm")
        op.execute(
            "ALTER TABLE conversations VALIDATE CONSTRAINT ck_conversations_dm_pair_ordered"
        )
