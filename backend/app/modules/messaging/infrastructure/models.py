from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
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
        CheckConstraint(
            "char_length(body) BETWEEN 1 AND 2000",
            name="ck_messages_body_len",
        ),
        CheckConstraint(
            "btrim(body) <> ''",
            name="ck_messages_body_not_blank",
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
