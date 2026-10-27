from __future__ import annotations

import re
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .errors import InvalidDate

_DATE_RE = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2}|\d{4})$")


def parse_total_arg(arg: str | None, today: date) -> date:
    value = (arg or "").strip().lower()
    if value in ("", "today"):
        return today
    if value in ("ytd", "yesterday"):
        return today - timedelta(days=1)

    match = _DATE_RE.fullmatch(value)
    if match is None:
        raise InvalidDate(arg)
    day, month, year_text = match.groups()
    year = int(year_text)
    if len(year_text) == 2:
        year += 2000
    try:
        return date(year, int(month), int(day))
    except ValueError as exc:
        raise InvalidDate(arg) from exc


def day_bounds_utc(day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, tzinfo=tz)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=tz)
    return start.astimezone(UTC), end.astimezone(UTC)
