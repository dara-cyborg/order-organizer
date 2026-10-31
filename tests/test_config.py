import pytest

from bot.config import ConfigurationError, Settings, load_settings


def _values() -> dict[str, str]:
    return {
        "BOT_TOKEN": "token",
        "CHAT_ID": "-100123",
        "THREAD_UNPAID": "10",
        "THREAD_PAID": "20",
        "THREAD_KOK": "30",
        "THREAD_PP": "40",
        "DB_PATH": "./data/orders.db",
        "TIMEZONE": "Asia/Phnom_Penh",
        "DATE_FORMAT": "%d/%m/%Y",
    }


def test_load_settings_parses_values_and_defaults() -> None:
    settings = load_settings(_values())

    assert isinstance(settings, Settings)
    assert settings.chat_id == -100123
    assert settings.allowed_user_ids == frozenset()
    assert settings.total_allowed_user_ids == frozenset()
    assert settings.mark_pending_as_paid is False
    assert settings.reply_on_parse_error is False
    assert settings.log_level == "INFO"
    assert settings.thread_pp == 40
    assert settings.pp_enabled is True


def test_load_settings_parses_optional_values() -> None:
    values = _values()
    values.update(
        {
            "ALLOWED_USER_IDS": "11, 22",
            "TOTAL_ALLOWED_USER_IDS": "33, 44",
            "MARK_PENDING_AS_PAID": "true",
            "REPLY_ON_PARSE_ERROR": "1",
            "LOG_LEVEL": "DEBUG",
        }
    )

    settings = load_settings(values)

    assert settings.allowed_user_ids == frozenset({11, 22})
    assert settings.total_allowed_user_ids == frozenset({33, 44})
    assert settings.mark_pending_as_paid is True
    assert settings.reply_on_parse_error is True
    assert settings.log_level == "DEBUG"


def test_load_settings_parses_v11_delete_policy_flags() -> None:
    values = _values()
    values.update(
        {
            "DELETE_UNPAID_ON_MOVE": "false",
            "DELETE_KOK_ON_PAID": "1",
            "SETTLE_KOK_BY_NAME": "off",
            "ON_DELETE_FAIL": "ignore",
        }
    )

    settings = load_settings(values)

    assert settings.delete_unpaid_on_move is False
    assert settings.delete_kok_on_paid is True
    assert settings.settle_kok_by_name is False
    assert settings.on_delete_fail == "ignore"


@pytest.mark.parametrize(
    "key",
    [
        "BOT_TOKEN",
        "CHAT_ID",
        "THREAD_UNPAID",
        "THREAD_PAID",
        "THREAD_KOK",
        "DB_PATH",
        "TIMEZONE",
        "DATE_FORMAT",
    ],
)
def test_load_settings_rejects_missing_required_values(key: str) -> None:
    values = _values()
    del values[key]

    with pytest.raises(ConfigurationError, match=key):
        load_settings(values)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("CHAT_ID", "not-an-int"),
        ("ALLOWED_USER_IDS", "1,nope"),
        ("MARK_PENDING_AS_PAID", "maybe"),
        ("TIMEZONE", "Not/AZone"),
    ],
)
def test_load_settings_rejects_invalid_values(key: str, value: str) -> None:
    values = _values()
    values[key] = value

    with pytest.raises(ConfigurationError):
        load_settings(values)
