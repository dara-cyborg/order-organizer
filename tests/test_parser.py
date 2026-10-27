from decimal import Decimal

import pytest

from bot.domain.parser import parse_message_text


@pytest.mark.parametrize(
    ("text", "name", "usd", "qty", "riel", "remark"),
    [
        (
            "Rin channvontey:26$=6=106000 no deli",
            "Rin channvontey",
            Decimal("26"),
            6,
            106000,
            "no deli",
        ),
        (
            "jenzxy Roth=9.5$=2=38000",
            "jenzxy Roth",
            Decimal("9.5"),
            2,
            38000,
            None,
        ),
        (
            "Borann Ouch =18.5$=5=75500",
            "Borann Ouch",
            Decimal("18.5"),
            5,
            75500,
            None,
        ),
        (
            "Srey neang =12$=3=49000",
            "Srey neang",
            Decimal("12"),
            3,
            49000,
            None,
        ),
        (
            "Sopha dy =5.5$=1=225000",
            "Sopha dy",
            Decimal("5.5"),
            1,
            225000,
            None,
        ),
        ("A=$5=1=20,000", "A", Decimal("5"), 1, 20000, None),
    ],
)
def test_parse_valid_line(
    text: str,
    name: str,
    usd: Decimal,
    qty: int,
    riel: int,
    remark: str | None,
) -> None:
    result = parse_message_text(text)

    assert len(result) == 1
    parsed = result[0]
    assert parsed.line_index == 0
    assert parsed.name == name
    assert parsed.total_usd == usd
    assert parsed.qty == qty
    assert parsed.total_riel == riel
    assert parsed.remark == remark


def test_parse_ignores_non_records_and_preserves_line_index() -> None:
    result = parse_message_text("❤️❤️\nSopha dy =5.5$=1=225000")

    assert len(result) == 1
    assert result[0].line_index == 1


def test_parse_multiple_records() -> None:
    text = "\n".join(
        [
            "Rin channvontey:26$=6=106000 no deli",
            "jenzxy Roth=9.5$=2=38000",
            "Borann Ouch =18.5$=5=75500",
            "Srey neang =12$=3=49000",
        ]
    )

    result = parse_message_text(text)

    assert len(result) == 4
    assert [item.line_index for item in result] == [0, 1, 2, 3]


@pytest.mark.parametrize(
    "text",
    ["hello everyone", "A=5$=0=1000", "=5$=1=1000", "A=5$=1"],
)
def test_parse_skips_invalid_or_non_matching_lines(text: str) -> None:
    assert parse_message_text(text) == []
