"""add message actions and search schema

Revision ID: 0009_message_actions_and_search
Revises: 0008_blocking_and_privacy
Create Date: 2026-12-28 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0009_message_actions_and_search"
down_revision: str | None = "0008_blocking_and_privacy"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "messages",
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "messages",
        sa.Column(
            "quoted_message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("messages.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )

    op.drop_constraint("ck_messages_body_len", "messages", type_="check")
    op.drop_constraint("ck_messages_body_not_blank", "messages", type_="check")

    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT ck_messages_body_active_or_deleted
        CHECK (
            (deleted_at IS NOT NULL AND body = '')
            OR (deleted_at IS NULL AND char_length(body) BETWEEN 1 AND 2000 AND btrim(body) <> '')
        ) NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT ck_messages_edited_after_created
        CHECK (edited_at IS NULL OR edited_at >= created_at) NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT ck_messages_deleted_after_created
        CHECK (deleted_at IS NULL OR deleted_at >= created_at) NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT ck_messages_no_self_quote
        CHECK (quoted_message_id IS NULL OR quoted_message_id <> id) NOT VALID
        """
    )

    op.create_index(
        "idx_messages_quoted_message_id",
        "messages",
        ["quoted_message_id"],
        postgresql_where=sa.text("quoted_message_id IS NOT NULL"),
    )

    with op.get_context().autocommit_block():
        op.execute("ALTER TABLE messages VALIDATE CONSTRAINT ck_messages_body_active_or_deleted")
        op.execute("ALTER TABLE messages VALIDATE CONSTRAINT ck_messages_edited_after_created")
        op.execute("ALTER TABLE messages VALIDATE CONSTRAINT ck_messages_deleted_after_created")
        op.execute("ALTER TABLE messages VALIDATE CONSTRAINT ck_messages_no_self_quote")


def downgrade() -> None:
    op.drop_index(
        "idx_messages_quoted_message_id",
        table_name="messages",
        if_exists=True,
    )
    op.drop_constraint("ck_messages_no_self_quote", "messages", type_="check")
    op.drop_constraint("ck_messages_deleted_after_created", "messages", type_="check")
    op.drop_constraint("ck_messages_edited_after_created", "messages", type_="check")
    op.drop_constraint("ck_messages_body_active_or_deleted", "messages", type_="check")

    op.execute("UPDATE messages SET body = 'This message was deleted' WHERE body = ''")

    op.drop_column("messages", "quoted_message_id")
    op.drop_column("messages", "deleted_at")
    op.drop_column("messages", "edited_at")

    op.create_check_constraint(
        "ck_messages_body_len",
        "messages",
        "char_length(body) BETWEEN 1 AND 2000",
    )
    op.create_check_constraint(
        "ck_messages_body_not_blank",
        "messages",
        "btrim(body) <> ''",
    )
