from datetime import date, datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from bot.domain.models import CashSummary
from bot.services.report_service import ReportService


class FakeRepo:
    def __init__(self) -> None:
        self.bounds = None

    def sum_cash(self, start_utc, end_utc):
        self.bounds = (start_utc, end_utc)
        return CashSummary(Decimal("21"), 1, Decimal("5"), 1)


def test_daily_total_uses_local_day_bounds() -> None:
    repo = FakeRepo()
    summary = ReportService(repo, ZoneInfo("Asia/Phnom_Penh")).daily_total(
        date(2026, 10, 28)
    )
    assert summary.total_usd == Decimal("26")
    assert repo.bounds == (
        datetime(2026, 10, 27, 17, tzinfo=timezone.utc),
        datetime(2026, 10, 28, 17, tzinfo=timezone.utc),
    )
