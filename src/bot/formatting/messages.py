from __future__ import annotations

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol
from zoneinfo import ZoneInfo

from ..domain.models import CashSummary, Order, OrderRangeSummary, Topic


class FormattingInfo(Protocol):
    timezone: str
    date_format: str


class ConfiguredMessageFormatter:
    def __init__(self, info: FormattingInfo) -> None:
        self._info = info

    def unpaid_post(self, order: Order) -> str:
        return unpaid_post(order, self._info)

    def paid_post(self, order: Order) -> str:
        return paid_post(order, self._info)

    def kok_post(self, order: Order) -> str:
        return kok_post(order, self._info)

    def pp_post(self, order: Order) -> str:
        return pp_post(order, self._info)

    def moved_notice(self, order: Order, topic: Topic) -> str:
        return moved_notice(order, topic)

    def luy_report(self, summary: OrderRangeSummary) -> str:
        return luy_report(summary)


def unpaid_post(order: Order, info: FormattingInfo) -> str:
    lines = [
        "🕐 មិនទាន់ pay",
        f"👤 ឈ្មោះ: {order.name}",
        f"📦 ចំនួនអីវ៉ាន់: {order.qty}",
        f"💵 សរុបជា $: {_format_usd(order.total_usd)}",
        f"💴 សរុបជា ៛: {_format_riel(order.total_riel)}",
    ]
    if order.remark:
        lines.append(f"📝 Remark: {order.remark}")
    lines.append(f"📅 Date: {_format_date(order.created_at, info)}")
    return "\n".join(lines)


def paid_post(order: Order, info: FormattingInfo) -> str:
    return "\n".join(
        [
            "✅ Paid",
            f"ឈ្មោះ: {order.name}",
            f"ចំនួនអីវ៉ាន់: {order.qty}",
            f"សរុបជា $: {_format_usd(order.total_usd)}",
            f"សរុបជា ៛: {_format_riel(order.total_riel)}",
            f"ថ្ងៃខែឆ្នាំ: {_format_date(order.created_at, info)}",
        ]
    )


def kok_post(order: Order, info: FormattingInfo) -> str:
    lines = ["📦 ទុកអីវ៉ាន់", f"Name: {order.name}", f"Qty: {order.qty}"]
    if order.prepaid_usd is not None:
        lines.append(f"Prepaid: {_format_usd(order.prepaid_usd)}")
    lines.extend(
        [
            f"Total: {_format_usd(order.total_usd)}",
            f"Date: {_format_date(order.created_at, info)}",
        ]
    )
    return "\n".join(lines)


def status_note(status) -> str:
    return {
        "PENDING": "🕐 មិនទាន់ pay",
        "PAID": "✅ pay ហើយ",
        "KOK": "📦 ទុកអីវ៉ាន់",
    }[status.value if hasattr(status, "value") else status]


def pp_post(order: Order, info: FormattingInfo) -> str:
    lines = [
        status_note(order.status),
        f"👤 ឈ្មោះ: {order.name}",
        f"🔢 ចំនួនអីវ៉ាន់: {order.qty}",
        f"💵 សរុបជា $: {_format_usd(order.total_usd)}",
        f"💴 សរុបជា ៛: {_format_riel(order.total_riel)}",
    ]
    if order.remark:
        lines.append(f"📝 Remark: {order.remark}")
    lines.append(f"📅 Date: {_format_date(order.created_at, info)}")
    return "\n".join(lines)


def moved_notice(order: Order, topic: Topic) -> str:
    return f"↪️ {order.name} — moved to {topic.value}"


def total_report(summary: CashSummary, day: date, date_format: str) -> str:
    formatted_day = day.strftime(date_format)
    if summary.paid_count == 0 and summary.kok_count == 0:
        return f"No payment recorded on {formatted_day}"
    return "\n".join(
        [
            f"💰 Money received — {formatted_day}",
            f"✅ Paid: {summary.paid_count} → {_format_usd(summary.paid_usd)}",
            f"📦 Kok prepaid: {summary.kok_count} → {_format_usd(summary.kok_usd)}",
            "━━━━━━━━━━",
            f"Total: {_format_usd(summary.total_usd)}",
        ]
    )


def luy_report(summary: OrderRangeSummary) -> str:
    return "\n".join(
        [
            "💰 Range total",
            f"📦 Orders: {summary.order_count}",
            f"💵 Total: {_format_usd(summary.total_usd)}",
            f"💴 Total: {_format_riel(summary.total_riel)}",
        ]
    )


def error_no_reply() -> str:
    return "Please reply to an order message"


def error_luy_general() -> str:
    return "Use /luy in the General topic"


def error_not_found() -> str:
    return "No order found"


def pp_already() -> str:
    return "already in PP"


def error_pp_disabled() -> str:
    return "PP is disabled"


def error_already_paid() -> str:
    return "Order is already paid"


def error_bad_amount() -> str:
    return "Invalid amount"


def error_prepaid_too_big() -> str:
    return "Prepaid amount cannot exceed total"


def error_not_authorized() -> str:
    return "You are not authorized"


def error_bad_date() -> str:
    return "Use /total, /total ytd or /total dd-mm-yy"


def _format_usd(value: Decimal) -> str:
    amount = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"${amount:,.2f}"


def _format_riel(value: int) -> str:
    return f"{value:,}៛"


def _format_date(value: datetime, info: FormattingInfo) -> str:
    if value.tzinfo is None:
        raise ValueError("Order timestamp must be timezone-aware")
    return value.astimezone(ZoneInfo(info.timezone)).strftime(info.date_format)
