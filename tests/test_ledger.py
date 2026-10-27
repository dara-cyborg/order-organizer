from datetime import datetime, timezone
from decimal import Decimal

from bot.domain.ledger import plan_kok, plan_paid
from bot.domain.models import Actor, EventType, MessageRef, Order, OrderStatus


ACTOR = Actor(1, "Staff")
AT = datetime(2026, 10, 27, tzinfo=timezone.utc)


def _order(
    order_id: int,
    total: str,
    status: OrderStatus = OrderStatus.PENDING,
    prepaid: str | None = None,
    name: str = "Customer",
) -> Order:
    return Order(
        id=order_id,
        ref=MessageRef(1, order_id),
        line_index=0,
        name=name,
        total_usd=Decimal(total),
        qty=1,
        total_riel=1000,
        remark=None,
        status=status,
        prepaid_usd=Decimal(prepaid) if prepaid is not None else None,
        unpaid_post_id=None,
        created_at=AT,
        author=ACTOR,
    )


def test_plan_kok_counts_only_new_prepaid_money() -> None:
    order = _order(1, "10", prepaid="2")
    transition = plan_kok(order, Decimal("5"), ACTOR, AT)[0]
    assert transition.event == EventType.KOK
    assert transition.cash_delta_usd == Decimal("3")
    assert transition.prepaid_usd == Decimal("5")


def test_plan_paid_settles_kok_without_double_counting_prepaid() -> None:
    paid = _order(1, "10", prepaid="2")
    settled = _order(2, "4", OrderStatus.KOK, "4")
    transitions = plan_paid(paid, [settled], ACTOR, AT)
    assert transitions[0].cash_delta_usd == Decimal("4")
    assert transitions[1].event == EventType.SETTLED
    assert transitions[1].cash_delta_usd == Decimal("0")
    assert sum((item.cash_delta_usd for item in transitions), Decimal("0")) == Decimal("4")
