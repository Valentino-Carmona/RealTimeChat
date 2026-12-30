"""make conversations.created_by_user_id nullable with ON DELETE SET NULL

Revision ID: 0013_creator_fk_set_null
Revises: 0012_groups_gov_departures
Create Date: 2026-12-29 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0013_creator_fk_set_null"
down_revision: str | None = "0012_groups_gov_departures"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FK_NAME = "conversations_created_by_user_id_fkey"


def upgrade() -> None:
    op.drop_constraint(_FK_NAME, "conversations", type_="foreignkey")
    op.alter_column(
        "conversations",
        "created_by_user_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=True,
    )
    op.create_foreign_key(
        _FK_NAME,
        "conversations",
        "users",
        ["created_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(_FK_NAME, "conversations", type_="foreignkey")
    op.execute("DELETE FROM conversations WHERE created_by_user_id IS NULL")
    op.alter_column(
        "conversations",
        "created_by_user_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=False,
    )
    op.create_foreign_key(
        _FK_NAME,
        "conversations",
        "users",
        ["created_by_user_id"],
        ["id"],
        ondelete="CASCADE",
    )
