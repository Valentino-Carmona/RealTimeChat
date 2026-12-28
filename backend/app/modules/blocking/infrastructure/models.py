from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    PrimaryKeyConstraint,
    asc,
    desc,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class UserBlockModel(Base):
    __tablename__ = "user_blocks"
    __table_args__ = (
        PrimaryKeyConstraint(
            "blocker_user_id",
            "blocked_user_id",
            name="pk_user_blocks",
        ),
        CheckConstraint(
            "blocker_user_id <> blocked_user_id",
            name="ck_user_blocks_no_self_block",
        ),
        Index(
            "idx_user_blocks_blocker_created",
            "blocker_user_id",
            desc("created_at"),
            asc("blocked_user_id"),
        ),
        Index(
            "idx_user_blocks_blocked_user_id",
            "blocked_user_id",
            "blocker_user_id",
        ),
    )

    blocker_user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    blocked_user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
