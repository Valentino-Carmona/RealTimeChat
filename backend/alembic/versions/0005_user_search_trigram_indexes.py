"""add pg_trgm gin indexes for user directory and sidebar search

Revision ID: 0005_user_search_trgm_indexes
Revises: 0004_realtime_sidebar_read
Create Date: 2026-12-27 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0005_user_search_trgm_indexes"
down_revision: str | None = "0004_realtime_sidebar_read"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    with op.get_context().autocommit_block():
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_username_norm_trgm
            ON users USING gin (username_normalized gin_trgm_ops)
            """
        )
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_display_name_lower_trgm
            ON users USING gin (lower(display_name) gin_trgm_ops)
            """
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_users_display_name_lower_trgm")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_users_username_norm_trgm")
