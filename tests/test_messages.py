from datetime import date, datetime, timezone
from decimal import Decimal

from bot.domain.models import (
    Actor,
    CashSummary,
    MessageRef,
    Order,
    OrderRangeSummary,
    OrderStatus,
)
from bot.formatting import messages


class FormatSettings:
    timezone = "Asia/Phnom_Penh"
    date_format = "%d/%m/%Y"


def _order(
    *,
    remark: str | None = "no deli",
    prepaid_usd: Decimal | None = None,
) -> Order:
    return Order(
        id=1,
        ref=MessageRef(-100, 42),
        line_index=0,
        name="Rin channvontey",
        total_usd=Decimal("26"),
        qty=6,
        total_riel=106000,
        remark=remark,
        status=OrderStatus.PENDING,
        prepaid_usd=prepaid_usd,
        unpaid_post_id=None,
        created_at=datetime(2026, 10, 27, 16, 30, tzinfo=timezone.utc),
        author=Actor(7, "Staff"),
    )


def test_unpaid_post_snapshot() -> None:
    assert messages.unpaid_post(_order(), FormatSettings()) == (
        "🕐 មិនទាន់ pay\n"
        "👤 Name: Rin channvontey\n"
        "📦 Qty: 6\n"
        "💵 Total: $26.00\n"
        "💴 Total: 106,000៛\n"
        "📝 Remark: no deli\n"
        "📅 Date: 27/10/2026"
    )


def test_unpaid_post_omits_empty_remark() -> None:
    assert "Remark:" not in messages.unpaid_post(_order(remark=None), FormatSettings())


def test_paid_post_snapshot() -> None:
    assert messages.paid_post(_order(), FormatSettings()) == (
        "✅ Paid\n"
        "Name: Rin channvontey\n"
        "Qty: 6\n"
        "Total USD: $26.00\n"
        "Total Riel: 106,000៛\n"
        "Date: 27/10/2026"
    )


def test_kok_post_snapshot_with_prepaid() -> None:
    assert messages.kok_post(_order(prepaid_usd=Decimal("5.5")), FormatSettings()) == (
        "📦 ទុកអីវ៉ាន់\n"
        "Name: Rin channvontey\n"
        "Qty: 6\n"
        "Prepaid: $5.50\n"
        "Total: $26.00\n"
        "Date: 27/10/2026"
    )


def test_kok_post_snapshot_without_prepaid() -> None:
    assert "Prepaid:" not in messages.kok_post(_order(), FormatSettings())


def test_error_messages() -> None:
    assert messages.error_no_reply() == "Please reply to an order message"
    assert messages.error_not_found() == "No order found"
    assert messages.error_already_paid() == "Order is already paid"
    assert messages.error_bad_amount() == "Invalid amount"
    assert messages.error_prepaid_too_big() == "Prepaid amount cannot exceed total"
    assert messages.error_not_authorized() == "You are not authorized"
    assert messages.error_bad_date() == "Use /total, /total ytd or /total dd-mm-yy"


def test_total_report_snapshot() -> None:
    summary = CashSummary(Decimal("120.50"), 2, Decimal("15"), 1)
    assert messages.total_report(summary, date(2026, 10, 27), "%d/%m/%Y") == (
        "💰 Money received — 27/10/2026\n"
        "✅ Paid: 2 → $120.50\n"
        "📦 Kok prepaid: 1 → $15.00\n"
        "━━━━━━━━━━\n"
        "Total: $135.50"
    )


def test_total_report_empty_snapshot() -> None:
    summary = CashSummary(Decimal("0"), 0, Decimal("0"), 0)
    assert messages.total_report(summary, date(2026, 10, 27), "%d/%m/%Y") == (
        "No payment recorded on 27/10/2026"
    )


def test_luy_report_snapshot() -> None:
    summary = OrderRangeSummary(3, Decimal("46.50"), 190000)
    assert messages.luy_report(summary) == (
        "💰 Range total\n" "📦 Orders: 3\n" "💵 Total: $46.50\n" "💴 Total: 190,000៛"
    )
