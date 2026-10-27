from __future__ import annotations

from decimal import Decimal

from .errors import AlreadyPaid
from .errors import InvalidAmount, PrepaidExceedsTotal
from .models import Order, OrderStatus


def can_mark_paid(status: OrderStatus) -> bool:
    """Return whether an order may transition to PAID."""
    if status == OrderStatus.PAID:
        raise AlreadyPaid("Order is already paid")
    return status in (OrderStatus.PENDING, OrderStatus.KOK)


def can_mark_kok(status: OrderStatus) -> bool:
    """Return whether an order may transition to KOK."""
    if status == OrderStatus.PAID:
        raise AlreadyPaid("Order is already paid")
    return status in (OrderStatus.PENDING, OrderStatus.KOK)


def ensure_can_pay(order: Order) -> None:
    can_mark_paid(order.status)


def ensure_can_kok(order: Order) -> None:
    can_mark_kok(order.status)


def ensure_prepaid_ok(order: Order, prepaid: Decimal) -> None:
    if not prepaid.is_finite() or prepaid <= 0:
        raise InvalidAmount("Prepaid amount must be greater than zero")
    if prepaid > order.total_usd:
        raise PrepaidExceedsTotal("Prepaid amount exceeds order total")
