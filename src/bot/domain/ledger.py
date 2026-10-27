from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from .models import Actor, EventType, Order, OrderStatus, Transition

ZERO = Decimal("0")


def plan_paid(
    order: Order,
    settled_kok: list[Order],
    actor: Actor,
    at: datetime,
) -> list[Transition]:
    own_prepaid = order.prepaid_usd or ZERO
    prior_prepaid = sum(
        (kok.prepaid_usd or ZERO for kok in settled_kok),
        ZERO,
    )
    cash = max(ZERO, order.total_usd - own_prepaid - prior_prepaid)
    main = Transition(
        order.id,
        OrderStatus.PAID,
        None,
        EventType.PAID,
        cash,
        actor,
        at,
    )
    extras = [
        Transition(
            kok.id,
            OrderStatus.PAID,
            None,
            EventType.SETTLED,
            ZERO,
            actor,
            at,
            related_order_id=order.id,
        )
        for kok in settled_kok
    ]
    return [main, *extras]


def plan_kok(
    order: Order,
    prepaid: Decimal | None,
    actor: Actor,
    at: datetime,
) -> list[Transition]:
    new_prepaid = prepaid if prepaid is not None else order.prepaid_usd
    delta = (new_prepaid or ZERO) - (order.prepaid_usd or ZERO)
    return [
        Transition(
            order.id,
            OrderStatus.KOK,
            new_prepaid,
            EventType.KOK,
            delta,
            actor,
            at,
        )
    ]
