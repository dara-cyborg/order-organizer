from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .errors import InvalidAmount

_USD_RE = re.compile(r"^\s*\$?\s*\d+(?:\.\d+)?\s*\$?\s*$")
_CENT = Decimal("0.01")


def parse_usd(raw: str) -> Decimal:
    """Parse a plain USD amount with an optional dollar sign."""
    if not isinstance(raw, str) or not _USD_RE.fullmatch(raw):
        raise InvalidAmount("Invalid USD amount")

    value_text = raw.strip().replace("$", "").replace(" ", "")
    try:
        value = Decimal(value_text)
    except InvalidOperation as exc:
        raise InvalidAmount("Invalid USD amount") from exc
    if not value.is_finite() or value < 0:
        raise InvalidAmount("Invalid USD amount")
    return value


def usd_to_cents(value: Decimal) -> int:
    """Convert a non-negative USD value to integer cents."""
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
        raise InvalidAmount("Invalid USD amount")
    try:
        rounded = value.quantize(_CENT, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise InvalidAmount("Invalid USD amount") from exc
    return int(rounded * 100)


def cents_to_usd(cents: int) -> Decimal:
    """Convert integer cents to a two-decimal USD value."""
    if isinstance(cents, bool) or not isinstance(cents, int) or cents < 0:
        raise InvalidAmount("Invalid USD cents")
    return (Decimal(cents) / 100).quantize(_CENT)
