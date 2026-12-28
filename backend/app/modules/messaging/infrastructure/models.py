from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Text,
    UniqueConstraint,
    desc,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class MessageModel(Base):
    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint("seq", name="uq_messages_seq"),
        UniqueConstraint("conversation_id", "id", name="uq_messages_conversation_id_id"),
        ForeignKeyConstraint(
            ["conversation_id", "quoted_message_id"],
            ["messages.conversation_id", "messages.id"],
            ondelete="SET NULL (quoted_message_id)",
            name="fk_messages_quoted_same_conversation",
        ),
        CheckConstraint(
            "(deleted_at IS NOT NULL AND body = '') "
            "OR (deleted_at IS NULL AND char_length(body) BETWEEN 1 AND 2000 "
            "AND btrim(body) <> '')",
            name="ck_messages_body_active_or_deleted",
        ),
        CheckConstraint(
            "edited_at IS NULL OR edited_at >= created_at",
            name="ck_messages_edited_after_created",
        ),
        CheckConstraint(
            "deleted_at IS NULL OR deleted_at >= created_at",
            name="ck_messages_deleted_after_created",
        ),
        CheckConstraint(
            "deleted_at IS NULL OR edited_at IS NULL",
            name="ck_messages_not_edited_and_deleted",
        ),
        CheckConstraint(
            "quoted_message_id IS NULL OR quoted_message_id <> id",
            name="ck_messages_no_self_quote",
        ),
        CheckConstraint(
            "visible_only_to_user_id IS NULL OR visible_only_to_user_id = sender_id",
            name="ck_messages_visible_only_to_sender",
        ),
        Index(
            "idx_messages_conversation_created_seq",
            "conversation_id",
            desc("created_at"),
            desc("seq"),
        ),
        Index(
            "idx_messages_conversation_seq_sender",
            "conversation_id",
            desc("seq"),
            "sender_id",
        ),
        Index("idx_messages_sender_id", "sender_id"),
        Index(
            "idx_messages_visible_only_to_user_id",
            "visible_only_to_user_id",
            postgresql_where=text("visible_only_to_user_id IS NOT NULL"),
        ),
        Index(
            "idx_messages_quoted_message_id",
            "quoted_message_id",
            postgresql_where=text("quoted_message_id IS NOT NULL"),
        ),
        Index(
            "idx_messages_body_lower_trgm",
            text("lower(body) gin_trgm_ops"),
            postgresql_using="gin",
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    seq: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        nullable=False,
    )
    conversation_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    sender_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    visible_only_to_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
    )
    edited_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    quoted_message_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
    )
