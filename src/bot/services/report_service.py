from __future__ import annotations

from datetime import date
from zoneinfo import ZoneInfo

from ..domain.dates import day_bounds_utc
from ..domain.models import CashSummary
from ..ports import OrderRepository


class ReportService:
    def __init__(self, repo: OrderRepository, tz: ZoneInfo) -> None:
        self._repo = repo
        self._tz = tz

    def daily_total(self, day: date) -> CashSummary:
        start, end = day_bounds_utc(day, self._tz)
        return self._repo.sum_cash(start, end)
