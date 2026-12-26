"""create direct messages, members, and messages schema

Revision ID: 0003_direct_messages_messages
Revises: 0002_hardening_idx_and_checks
Create Date: 2026-12-26 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003_direct_messages_messages"
down_revision: str | None = "0002_hardening_idx_and_checks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "conversations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "type",
            sa.String(length=16),
            server_default=sa.text("'dm'"),
            nullable=False,
        ),
        sa.Column("dm_user_low_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dm_user_high_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("type = 'dm'", name="ck_conversations_type_dm"),
        sa.CheckConstraint(
            "dm_user_low_id < dm_user_high_id",
            name="ck_conversations_dm_pair_ordered",
        ),
        sa.CheckConstraint(
            "last_message_at IS NULL OR last_message_at >= created_at",
            name="ck_conversations_last_msg_after_create",
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["dm_user_high_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["dm_user_low_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "dm_user_low_id",
            "dm_user_high_id",
            name="uq_conversations_dm_pair",
        ),
    )
    op.create_index(
        "idx_conversations_dm_user_low_id",
        "conversations",
        ["dm_user_low_id"],
        unique=False,
    )
    op.create_index(
        "idx_conversations_dm_user_high_id",
        "conversations",
        ["dm_user_high_id"],
        unique=False,
    )
    op.create_index(
        "idx_conversations_created_by_user_id",
        "conversations",
        ["created_by_user_id"],
        unique=False,
    )

    op.create_table(
        "conversation_members",
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "joined_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "opened_at IS NULL OR opened_at >= joined_at",
            name="ck_conversation_members_opened_after_join",
        ),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("conversation_id", "user_id"),
    )
    op.create_index(
        "idx_conversation_members_user_id",
        "conversation_members",
        ["user_id", "conversation_id"],
        unique=False,
    )

    op.create_table(
        "messages",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "seq",
            sa.BigInteger(),
            sa.Identity(always=True),
            nullable=False,
        ),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sender_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_length(body) BETWEEN 1 AND 2000",
            name="ck_messages_body_len",
        ),
        sa.CheckConstraint(
            "btrim(body) <> ''",
            name="ck_messages_body_not_blank",
        ),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sender_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("seq", name="uq_messages_seq"),
    )
    op.create_index(
        "idx_messages_conversation_created_seq",
        "messages",
        ["conversation_id", sa.text("created_at DESC"), sa.text("seq DESC")],
        unique=False,
    )
    op.create_index(
        "idx_messages_sender_id",
        "messages",
        ["sender_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_messages_sender_id", table_name="messages")
    op.drop_index("idx_messages_conversation_created_seq", table_name="messages")
    op.drop_table("messages")

    op.drop_index("idx_conversation_members_user_id", table_name="conversation_members")
    op.drop_table("conversation_members")

    op.drop_index("idx_conversations_created_by_user_id", table_name="conversations")
    op.drop_index("idx_conversations_dm_user_high_id", table_name="conversations")
    op.drop_index("idx_conversations_dm_user_low_id", table_name="conversations")
    op.drop_table("conversations")
