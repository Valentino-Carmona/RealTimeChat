from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

logger = logging.getLogger(__name__)

TYPING_TTL_SECONDS = 5.0


@dataclass(frozen=True, slots=True)
class ActiveTyper:
    user_id: UUID
    display_name: str
    started_at_utc: datetime


TypingExpiryCallback = Callable[[UUID, tuple[ActiveTyper, ...]], Awaitable[None]]


@dataclass(slots=True)
class _TypingEntry:
    conversation_id: UUID
    user_id: UUID
    display_name: str
    started_at_utc: datetime
    expiry_task: asyncio.Task[None] | None = None


class InMemoryTypingTracker:
    """Ephemeral in-memory tracker for active typing indicators with auto-expiry."""

    def __init__(self, *, ttl_seconds: float = TYPING_TTL_SECONDS) -> None:
        self._ttl_seconds = ttl_seconds
        self._by_conversation: dict[UUID, dict[UUID, _TypingEntry]] = {}
        self._expiry_callback: TypingExpiryCallback | None = None

    def set_expiry_callback(self, callback: TypingExpiryCallback | None) -> None:
        self._expiry_callback = callback

    def _sorted_typers(self, conversation_id: UUID) -> tuple[ActiveTyper, ...]:
        entries = self._by_conversation.get(conversation_id)
        if not entries:
            return ()
        ordered = sorted(entries.values(), key=lambda e: (e.started_at_utc, e.user_id))
        return tuple(
            ActiveTyper(
                user_id=entry.user_id,
                display_name=entry.display_name,
                started_at_utc=entry.started_at_utc,
            )
            for entry in ordered
        )

    def _cancel_task(self, entry: _TypingEntry) -> None:
        task = entry.expiry_task
        if task is not None and not task.done():
            try:
                current = asyncio.current_task()
            except RuntimeError:
                current = None
            if task is not current:
                task.cancel()
        entry.expiry_task = None

    def _schedule_expiry(self, entry: _TypingEntry) -> None:
        self._cancel_task(entry)
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return

        async def _expire() -> None:
            try:
                await asyncio.sleep(self._ttl_seconds)
            except asyncio.CancelledError:
                return
            changed, remaining = self.stop_typing(
                conversation_id=entry.conversation_id,
                user_id=entry.user_id,
                expected_started_at=entry.started_at_utc,
            )
            if changed and self._expiry_callback is not None:
                try:
                    await self._expiry_callback(entry.conversation_id, remaining)
                except Exception:
                    logger.exception(
                        "Typing expiry callback failed",
                        extra={
                            "event": "typing_expiry_callback_failed",
                            "conversation_id": str(entry.conversation_id),
                        },
                    )

        entry.expiry_task = loop.create_task(_expire())

    def get_typers(self, conversation_id: UUID) -> tuple[ActiveTyper, ...]:
        return self._sorted_typers(conversation_id)

    def start_typing(
        self,
        *,
        conversation_id: UUID,
        user_id: UUID,
        display_name: str,
        now_utc: datetime | None = None,
    ) -> tuple[bool, tuple[ActiveTyper, ...]]:
        conv_entries = self._by_conversation.setdefault(conversation_id, {})
        existing = conv_entries.get(user_id)
        if existing is not None:
            changed = existing.display_name != display_name
            existing.display_name = display_name
            self._schedule_expiry(existing)
            return changed, self._sorted_typers(conversation_id)

        started_at = datetime.now(UTC) if now_utc is None else now_utc
        entry = _TypingEntry(
            conversation_id=conversation_id,
            user_id=user_id,
            display_name=display_name,
            started_at_utc=started_at,
        )
        conv_entries[user_id] = entry
        self._schedule_expiry(entry)
        return True, self._sorted_typers(conversation_id)

    def stop_typing(
        self,
        *,
        conversation_id: UUID,
        user_id: UUID,
        expected_started_at: datetime | None = None,
    ) -> tuple[bool, tuple[ActiveTyper, ...]]:
        conv_entries = self._by_conversation.get(conversation_id)
        if not conv_entries:
            return False, ()
        entry = conv_entries.get(user_id)
        if entry is None:
            return False, self._sorted_typers(conversation_id)
        if expected_started_at is not None and entry.started_at_utc != expected_started_at:
            return False, self._sorted_typers(conversation_id)

        self._cancel_task(entry)
        conv_entries.pop(user_id, None)
        if not conv_entries:
            self._by_conversation.pop(conversation_id, None)
            return True, ()
        return True, self._sorted_typers(conversation_id)

    def clear_conversation(self, conversation_id: UUID) -> tuple[bool, tuple[ActiveTyper, ...]]:
        conv_entries = self._by_conversation.pop(conversation_id, None)
        if not conv_entries:
            return False, ()
        for entry in conv_entries.values():
            self._cancel_task(entry)
        return True, ()

    def clear_user(self, user_id: UUID) -> dict[UUID, tuple[ActiveTyper, ...]]:
        affected: dict[UUID, tuple[ActiveTyper, ...]] = {}
        for conversation_id in list(self._by_conversation.keys()):
            changed, remaining = self.stop_typing(
                conversation_id=conversation_id,
                user_id=user_id,
            )
            if changed:
                affected[conversation_id] = remaining
        return affected

    def clear_all(self) -> None:
        for conv_entries in self._by_conversation.values():
            for entry in conv_entries.values():
                self._cancel_task(entry)
        self._by_conversation.clear()
