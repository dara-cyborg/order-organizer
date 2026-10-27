import pytest

from bot.domain.errors import AlreadyPaid
from bot.domain.models import OrderStatus
from bot.domain.rules import can_mark_kok, can_mark_paid


@pytest.mark.parametrize("status", [OrderStatus.PENDING, OrderStatus.KOK])
def test_pending_and_kok_can_be_marked_paid(status: OrderStatus) -> None:
    assert can_mark_paid(status) is True


@pytest.mark.parametrize("status", [OrderStatus.PENDING, OrderStatus.KOK])
def test_pending_and_kok_can_be_marked_kok(status: OrderStatus) -> None:
    assert can_mark_kok(status) is True


def test_paid_cannot_be_marked_paid_or_kok() -> None:
    with pytest.raises(AlreadyPaid):
        can_mark_paid(OrderStatus.PAID)
    with pytest.raises(AlreadyPaid):
        can_mark_kok(OrderStatus.PAID)
