from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum


class OrderStatus(str, Enum):
    PENDING = "PENDING"
    PAID = "PAID"
    KOK = "KOK"


class Topic(str, Enum):
    GENERAL = "GENERAL"
    UNPAID = "UNPAID"
    PAID = "PAID"
    KOK = "KOK"
    PP = "PP"


class EventType(str, Enum):
    CREATED = "CREATED"
    EDITED = "EDITED"
    PAID = "PAID"
    KOK = "KOK"
    SETTLED = "SETTLED"


@dataclass(frozen=True)
class MessageRef:
    chat_id: int
    message_id: int


@dataclass(frozen=True)
class ParsedLine:
    line_index: int
    name: str
    total_usd: Decimal
    qty: int
    total_riel: int
    remark: str | None
    pp: bool = False


@dataclass(frozen=True)
class Actor:
    user_id: int
    display_name: str


@dataclass(frozen=True)
class IncomingMessage:
    ref: MessageRef
    text: str
    sent_at: datetime
    author: Actor


@dataclass
class Order:
    id: int
    ref: MessageRef
    line_index: int
    name: str
    total_usd: Decimal
    qty: int
    total_riel: int
    remark: str | None
    status: OrderStatus
    prepaid_usd: Decimal | None
    unpaid_post_id: int | None
    created_at: datetime
    author: Actor
    name_key: str = ""
    posts: dict[Topic, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Transition:
    order_id: int
    new_status: OrderStatus
    prepaid_usd: Decimal | None
    event: EventType
    cash_delta_usd: Decimal
    actor: Actor
    occurred_at: datetime
    related_order_id: int | None = None


@dataclass(frozen=True)
class CashSummary:
    paid_usd: Decimal
    paid_count: int
    kok_usd: Decimal
    kok_count: int

    @property
    def total_usd(self) -> Decimal:
        return self.paid_usd + self.kok_usd


@dataclass(frozen=True)
class OrderRangeSummary:
    order_count: int
    total_usd: Decimal
    total_riel: int
