from __future__ import annotations

from collections.abc import Awaitable
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from .domain.models import (
    Actor,
    CashSummary,
    IncomingMessage,
    MessageRef,
    Order,
    OrderRangeSummary,
    OrderStatus,
    ParsedLine,
    Topic,
    Transition,
)


class OrderRepository(Protocol):
    def upsert_order(self, msg: IncomingMessage, line: ParsedLine) -> Order: ...

    def find_by_message(self, ref: MessageRef) -> list[Order]: ...

    def find_open_kok_by_name(
        self, chat_id: int, name_key: str, exclude_ids: set[int]
    ) -> list[Order]: ...

    def set_unpaid_post_id(self, order_id: int, post_id: int) -> None: ...

    def set_post(self, order_id: int, topic: Topic, message_id: int) -> None: ...

    def clear_post(self, order_id: int, topic: Topic) -> None: ...

    def apply(self, transitions: list[Transition]) -> list[Order]: ...

    def sum_cash(self, start_utc: datetime, end_utc: datetime) -> CashSummary: ...

    def sum_order_range(self, ref: MessageRef) -> OrderRangeSummary: ...

    def update_status(
        self,
        order_id: int,
        status: OrderStatus,
        actor: Actor,
        prepaid_usd: Decimal | None = None,
    ) -> Order: ...


class Publisher(Protocol):
    def post(self, topic: Topic, text: str) -> Awaitable[int]: ...

    def edit(self, topic: Topic, message_id: int, text: str) -> Awaitable[None]: ...

    def delete(self, topic: Topic, message_id: int) -> Awaitable[None]: ...


class MessageFormatter(Protocol):
    def unpaid_post(self, order: Order) -> str: ...

    def paid_post(self, order: Order) -> str: ...

    def kok_post(self, order: Order) -> str: ...

    def pp_post(self, order: Order) -> str: ...

    def luy_report(self, summary: OrderRangeSummary) -> str: ...

    def moved_notice(self, order: Order, topic: Topic) -> str: ...
