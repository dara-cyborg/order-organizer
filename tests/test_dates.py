from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from bot.domain.dates import day_bounds_utc, parse_total_arg
from bot.domain.errors import InvalidDate


def test_parse_total_arg_aliases_and_formats() -> None:
    today = date(2026, 10, 27)
    assert parse_total_arg(None, today) == today
    assert parse_total_arg("today", today) == today
    assert parse_total_arg("ytd", today) == date(2026, 10, 26)
    assert parse_total_arg("yesterday", today) == date(2026, 10, 26)
    assert parse_total_arg("27-10-26", today) == today
    assert parse_total_arg("27/10/2026", today) == today
    assert parse_total_arg("27.10.2026", today) == today


@pytest.mark.parametrize("value", ["tomorrow", "31-02-26", "27-10-"])
def test_parse_total_arg_rejects_invalid_dates(value: str) -> None:
    with pytest.raises(InvalidDate):
        parse_total_arg(value, date(2026, 10, 27))


def test_day_bounds_use_local_timezone_and_return_utc() -> None:
    start, end = day_bounds_utc(date(2026, 10, 27), ZoneInfo("Asia/Phnom_Penh"))
    assert start == datetime(2026, 10, 26, 17, tzinfo=timezone.utc)
    assert end == datetime(2026, 10, 27, 17, tzinfo=timezone.utc)


def test_event_boundary_belongs_to_the_next_local_day() -> None:
    event = datetime(2026, 10, 27, 18, 30, tzinfo=timezone.utc)
    day_27 = day_bounds_utc(date(2026, 10, 27), ZoneInfo("Asia/Phnom_Penh"))
    day_28 = day_bounds_utc(date(2026, 10, 28), ZoneInfo("Asia/Phnom_Penh"))
    assert not (day_27[0] <= event < day_27[1])
    assert day_28[0] <= event < day_28[1]
