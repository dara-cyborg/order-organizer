from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv


class ConfigurationError(ValueError):
    """Raised when the application configuration is missing or invalid."""


@dataclass(frozen=True)
class Settings:
    bot_token: str
    chat_id: int
    thread_unpaid: int
    thread_paid: int
    thread_kok: int
    thread_pp: int | None
    pp_enabled: bool
    allowed_user_ids: frozenset[int]
    total_allowed_user_ids: frozenset[int]
    db_path: str
    timezone: str
    date_format: str
    mark_pending_as_paid: bool
    reply_on_parse_error: bool
    log_level: str
    delete_unpaid_on_move: bool
    delete_kok_on_paid: bool
    settle_kok_by_name: bool
    on_delete_fail: str


def load_settings(
    values: Mapping[str, str] | None = None,
    dotenv_path: str | os.PathLike[str] | None = None,
) -> Settings:
    """Load and validate settings once from a mapping or the process environment."""
    if values is None:
        load_dotenv(dotenv_path=dotenv_path)
        values = os.environ

    bot_token = _required(values, "BOT_TOKEN")
    db_path = _required(values, "DB_PATH")
    timezone = _required(values, "TIMEZONE")
    date_format = _required(values, "DATE_FORMAT")
    _validate_timezone(timezone)

    pp_enabled = _boolean(values, "PP_ENABLED", True)
    thread_pp = _integer(values, "THREAD_PP") if pp_enabled else None
    return Settings(
        bot_token=bot_token,
        chat_id=_integer(values, "CHAT_ID"),
        thread_unpaid=_integer(values, "THREAD_UNPAID"),
        thread_paid=_integer(values, "THREAD_PAID"),
        thread_kok=_integer(values, "THREAD_KOK"),
        thread_pp=thread_pp,
        pp_enabled=pp_enabled,
        allowed_user_ids=_integer_set(values.get("ALLOWED_USER_IDS", "")),
        total_allowed_user_ids=_integer_set(values.get("TOTAL_ALLOWED_USER_IDS", "")),
        db_path=db_path,
        timezone=timezone,
        date_format=date_format,
        mark_pending_as_paid=_boolean(values, "MARK_PENDING_AS_PAID", False),
        reply_on_parse_error=_boolean(values, "REPLY_ON_PARSE_ERROR", False),
        log_level=values.get("LOG_LEVEL", "INFO").strip() or "INFO",
        delete_unpaid_on_move=_boolean(values, "DELETE_UNPAID_ON_MOVE", True),
        delete_kok_on_paid=_boolean(values, "DELETE_KOK_ON_PAID", True),
        settle_kok_by_name=_boolean(values, "SETTLE_KOK_BY_NAME", True),
        on_delete_fail=_delete_failure_mode(values.get("ON_DELETE_FAIL", "edit")),
    )


def _required(values: Mapping[str, str], key: str) -> str:
    value = values.get(key, "").strip()
    if not value:
        raise ConfigurationError(f"Missing required configuration value: {key}")
    return value


def _integer(values: Mapping[str, str], key: str) -> int:
    raw = _required(values, key)
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigurationError(
            f"Configuration value {key} must be an integer"
        ) from exc


def _integer_set(raw: str) -> frozenset[int]:
    if not raw.strip():
        return frozenset()
    result: set[int] = set()
    for item in raw.split(","):
        try:
            result.add(int(item.strip()))
        except ValueError as exc:
            raise ConfigurationError(
                "Configuration value ALLOWED_USER_IDS must contain integers"
            ) from exc
    return frozenset(result)


def _boolean(values: Mapping[str, str], key: str, default: bool) -> bool:
    raw = values.get(key)
    if raw is None or not raw.strip():
        return default
    normalized = raw.strip().lower()
    if normalized in {"true", "1", "yes", "on"}:
        return True
    if normalized in {"false", "0", "no", "off"}:
        return False
    raise ConfigurationError(f"Configuration value {key} must be a boolean")


def _validate_timezone(value: str) -> None:
    try:
        ZoneInfo(value)
    except ZoneInfoNotFoundError as exc:
        raise ConfigurationError(f"Unknown timezone: {value}") from exc


def _delete_failure_mode(raw: str) -> str:
    value = raw.strip().lower()
    if value not in {"edit", "ignore"}:
        raise ConfigurationError(
            "Configuration value ON_DELETE_FAIL must be edit or ignore"
        )
    return value
