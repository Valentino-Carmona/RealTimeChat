from __future__ import annotations

from typing import TYPE_CHECKING, cast

from fastapi import Request
from starlette.requests import HTTPConnection

if TYPE_CHECKING:
    from app.modules.blocking.domain.ports import BlockPresenceNotifier
    from app.modules.conversations.domain.ports import ConversationReceiptHook
    from app.modules.realtime.domain.ports import RealtimeBroker, RealtimeLifecycleHandler
    from app.modules.realtime.infrastructure.ticket_store import InMemoryWsTicketStore


def get_realtime_broker(connection: HTTPConnection) -> RealtimeBroker:
    return cast("RealtimeBroker", connection.app.state.realtime_broker)


def get_realtime_lifecycle_handler(connection: HTTPConnection) -> RealtimeLifecycleHandler:
    return cast("RealtimeLifecycleHandler", connection.app.state.realtime_lifecycle_handler)


def get_conversation_receipt_hook(request: Request) -> ConversationReceiptHook:
    return cast("ConversationReceiptHook", request.app.state.conversation_receipt_hook)


def get_block_presence_notifier(request: Request) -> BlockPresenceNotifier:
    return cast("BlockPresenceNotifier", request.app.state.block_presence_notifier)


def get_ws_ticket_store(connection: HTTPConnection) -> InMemoryWsTicketStore:
    return cast("InMemoryWsTicketStore", connection.app.state.ws_ticket_store)
