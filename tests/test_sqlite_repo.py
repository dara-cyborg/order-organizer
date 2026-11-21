import sqlite3
from datetime import datetime, timezone
from decimal import Decimal

from bot.domain.models import (
    Actor,
    IncomingMessage,
    MessageRef,
    OrderStatus,
    ParsedLine,
    Topic,
)
from bot.storage.sqlite_repo import SQLiteOrderRepository


def _message(message_id: int = 42, text: str = "order") -> IncomingMessage:
    return IncomingMessage(
        ref=MessageRef(-100, message_id),
        text=text,
        sent_at=datetime(2026, 10, 27, 5, 0, tzinfo=timezone.utc),
        author=Actor(7, "Staff"),
    )


def _line(name: str = "Rin", usd: str = "26", line_index: int = 0) -> ParsedLine:
    return ParsedLine(line_index, name, Decimal(usd), 2, 106000, "no deli")


def test_schema_is_applied_and_upsert_is_idempotent() -> None:
    connection = sqlite3.connect(":memory:")
    repo = SQLiteOrderRepository(connection)

    first = repo.upsert_order(_message(), _line())
    second = repo.upsert_order(_message(), _line(name="Updated", usd="27"))

    assert first.id == second.id
    assert second.name == "Updated"
    assert second.total_usd == Decimal("27.00")
    assert len(repo.find_by_message(MessageRef(-100, 42))) == 1
    assert connection.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 1
    assert connection.execute("SELECT COUNT(*) FROM order_events").fetchone()[0] == 2


def test_find_matches_source_message_and_unpaid_post_id() -> None:
    repo = SQLiteOrderRepository(sqlite3.connect(":memory:"))
    order = repo.upsert_order(_message(), _line())
    repo.set_unpaid_post_id(order.id, 9001)

    by_source = repo.find_by_message(MessageRef(-100, 42))
    by_post = repo.find_by_message(MessageRef(-100, 9001))

    assert [item.id for item in by_source] == [order.id]
    assert [item.id for item in by_post] == [order.id]
    assert by_source[0].posts == {Topic.UNPAID: 9001}
    repo.clear_post(order.id, Topic.UNPAID)
    assert repo.find_by_message(MessageRef(-100, 9001)) == []
    assert repo.find_by_message(MessageRef(-100, 42))[0].id == order.id


def test_edit_does_not_change_non_pending_order() -> None:
    repo = SQLiteOrderRepository(sqlite3.connect(":memory:"))
    order = repo.upsert_order(_message(), _line())
    paid = repo.update_status(order.id, OrderStatus.PAID, Actor(8, "Cashier"))

    edited = repo.upsert_order(_message(text="edited"), _line(name="Changed", usd="99"))

    assert paid.status == OrderStatus.PAID
    assert edited.status == OrderStatus.PAID
    assert edited.name == "Rin"
    assert edited.total_usd == Decimal("26.00")


def test_update_status_persists_prepaid_amount() -> None:
    repo = SQLiteOrderRepository(sqlite3.connect(":memory:"))
    order = repo.upsert_order(_message(), _line())

    updated = repo.update_status(
        order.id, OrderStatus.KOK, Actor(8, "Cashier"), Decimal("5")
    )

    assert updated.status == OrderStatus.KOK
    assert updated.prepaid_usd == Decimal("5.00")


def test_file_database_creates_missing_parent_directory(tmp_path) -> None:
    database = tmp_path / "data" / "orders.db"

    repo = SQLiteOrderRepository(database)
    order = repo.upsert_order(_message(), _line())
    repo.close()

    assert database.exists()
    assert order.name == "Rin"


def test_sum_cash_groups_paid_and_kok_and_uses_half_open_range() -> None:
    connection = sqlite3.connect(":memory:")
    repo = SQLiteOrderRepository(connection)
    order = repo.upsert_order(_message(), _line())
    connection.executemany(
        """
        INSERT INTO order_events
          (order_id, event, created_at, cash_delta_usd_cents)
        VALUES (?, ?, ?, ?)
        """,
        [
            (order.id, "PAID", "2026-10-27T17:00:00+00:00", 2100),
            (order.id, "KOK", "2026-10-27T18:30:00+00:00", 500),
            (order.id, "KOK", "2026-10-27T18:31:00+00:00", -100),
            (order.id, "SETTLED", "2026-10-27T18:32:00+00:00", 999),
            (order.id, "CREATED", "2026-10-27T18:33:00+00:00", 999),
            (order.id, "EDITED", "2026-10-27T18:34:00+00:00", 999),
            (order.id, "PAID", "2026-10-28T17:00:00+00:00", 700),
        ],
    )
    connection.commit()

    summary = repo.sum_cash(
        datetime(2026, 10, 27, 17, tzinfo=timezone.utc),
        datetime(2026, 10, 28, 17, tzinfo=timezone.utc),
    )

    assert summary.paid_usd == Decimal("21")
    assert summary.paid_count == 1
    assert summary.kok_usd == Decimal("4")
    assert summary.kok_count == 2


def test_sum_cash_empty_range_returns_zero_summary() -> None:
    repo = SQLiteOrderRepository(sqlite3.connect(":memory:"))
    summary = repo.sum_cash(
        datetime(2026, 10, 27, tzinfo=timezone.utc),
        datetime(2026, 10, 28, tzinfo=timezone.utc),
    )

    assert summary.paid_usd == Decimal("0")
    assert summary.paid_count == 0
    assert summary.kok_usd == Decimal("0")
    assert summary.kok_count == 0


def test_sum_order_range_includes_all_statuses_from_reply_to_end() -> None:
    connection = sqlite3.connect(":memory:")
    repo = SQLiteOrderRepository(connection)

    first = repo.upsert_order(
        IncomingMessage(
            MessageRef(-100, 40),
            "A",
            datetime(2026, 10, 27, 5, tzinfo=timezone.utc),
            Actor(7, "Staff"),
        ),
        _line(name="A", usd="10", line_index=0),
    )
    repo.upsert_order(
        IncomingMessage(
            MessageRef(-100, 41),
            "B",
            datetime(2026, 10, 27, 6, tzinfo=timezone.utc),
            Actor(7, "Staff"),
        ),
        _line(name="B", usd="26", line_index=0),
    )
    end = repo.upsert_order(
        IncomingMessage(
            MessageRef(-100, 42),
            "C",
            datetime(2026, 10, 27, 7, tzinfo=timezone.utc),
            Actor(7, "Staff"),
        ),
        _line(name="C", usd="12.5", line_index=0),
    )
    repo.update_status(first.id, OrderStatus.PAID, Actor(8, "Cashier"))
    repo.update_status(end.id, OrderStatus.KOK, Actor(8, "Cashier"), Decimal(5))

    summary = repo.sum_order_range(MessageRef(-100, 41))

    assert summary.order_count == 2
    assert summary.total_usd == Decimal("38.50")
    assert summary.total_riel == 212000


def test_sum_order_range_includes_whole_start_message() -> None:
    connection = sqlite3.connect(":memory:")
    repo = SQLiteOrderRepository(connection)

    repo.upsert_order(
        _message(message_id=41),
        _line(name="A", usd="10", line_index=0),
    )
    repo.upsert_order(
        _message(message_id=41),
        _line(name="B", usd="20", line_index=1),
    )
    repo.upsert_order(
        _message(message_id=42),
        _line(name="C", usd="30", line_index=0),
    )

    summary = repo.sum_order_range(MessageRef(-100, 41))

    assert summary.order_count == 3
    assert summary.total_usd == Decimal("60.00")
    assert summary.total_riel == 318000
