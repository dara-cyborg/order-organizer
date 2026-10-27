from decimal import Decimal

import pytest

from bot.domain.errors import InvalidAmount
from bot.domain.money import cents_to_usd, parse_usd, usd_to_cents


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("5", Decimal("5")),
        ("5$", Decimal("5")),
        ("$5", Decimal("5")),
        ("5.5$", Decimal("5.5")),
        (" $ 5.50 ", Decimal("5.50")),
    ],
)
def test_parse_usd_accepts_supported_forms(raw: str, expected: Decimal) -> None:
    assert parse_usd(raw) == expected


@pytest.mark.parametrize("raw", ["", "abc", "-3", "5$$"])
def test_parse_usd_rejects_invalid_forms(raw: str) -> None:
    with pytest.raises(InvalidAmount):
        parse_usd(raw)


def test_money_converts_to_and_from_cents() -> None:
    assert usd_to_cents(Decimal("26")) == 2600
    assert usd_to_cents(Decimal("5.50")) == 550
    assert cents_to_usd(550) == Decimal("5.50")


def test_money_rounds_half_up_to_cents() -> None:
    assert usd_to_cents(Decimal("1.235")) == 124


@pytest.mark.parametrize("value", [Decimal("-1"), Decimal("NaN"), Decimal("Infinity")])
def test_usd_to_cents_rejects_invalid_values(value: Decimal) -> None:
    with pytest.raises(InvalidAmount):
        usd_to_cents(value)
