from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from ..domain.models import (
    Actor,
    CashSummary,
    IncomingMessage,
    MessageRef,
    Order,
    OrderRangeSummary,
    OrderStatus,
    ParsedLine,
    Topic,
    Transition,
)
from ..domain.money import cents_to_usd, usd_to_cents
from ..domain.names import normalize_name

_MIGRATIONS_PATH = Path(__file__).with_name("migrations")


class SQLiteOrderRepository:
    def __init__(self, database: str | Path | sqlite3.Connection) -> None:
        if isinstance(database, sqlite3.Connection):
            self._connection = database
            self._owns_connection = False
        else:
            database_path = Path(database)
            if str(database_path) != ":memory:":
                database_path.parent.mkdir(parents=True, exist_ok=True)
            self._connection = sqlite3.connect(str(database_path))
            self._owns_connection = True
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._apply_migrations()

    def close(self) -> None:
        if self._owns_connection:
            self._connection.close()

    def upsert_order(self, msg: IncomingMessage, line: ParsedLine) -> Order:
        now = _utc_now()
        existing = self._connection.execute(
            """
            SELECT * FROM orders
            WHERE chat_id = ? AND message_id = ? AND line_index = ?
            """,
            (msg.ref.chat_id, msg.ref.message_id, line.line_index),
        ).fetchone()
        if existing is None:
            cursor = self._connection.execute(
                """
                INSERT INTO orders (
                    chat_id, message_id, line_index, name, total_usd_cents,
                    qty, total_riel, remark, status, author_id, author_name,
                    created_at, updated_at, name_key
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    msg.ref.chat_id,
                    msg.ref.message_id,
                    line.line_index,
                    line.name,
                    usd_to_cents(line.total_usd),
                    line.qty,
                    line.total_riel,
                    line.remark,
                    OrderStatus.PENDING.value,
                    msg.author.user_id,
                    msg.author.display_name,
                    _iso(msg.sent_at),
                    now,
                    normalize_name(line.name),
                ),
            )
            order_id = cursor.lastrowid
            self._record_event(order_id, "CREATED", msg.author, None, now)
        else:
            order_id = existing["id"]
            if existing["status"] == OrderStatus.PENDING.value:
                self._connection.execute(
                    """
                    UPDATE orders
                    SET name = ?, total_usd_cents = ?, qty = ?, total_riel = ?,
                        remark = ?, author_id = ?, author_name = ?, updated_at = ?
                        , name_key = ?
                    WHERE id = ?
                    """,
                    (
                        line.name,
                        usd_to_cents(line.total_usd),
                        line.qty,
                        line.total_riel,
                        line.remark,
                        msg.author.user_id,
                        msg.author.display_name,
                        now,
                        normalize_name(line.name),
                        order_id,
                    ),
                )
                self._record_event(order_id, "EDITED", msg.author, None, now)
        self._connection.commit()
        return self._get_by_id(order_id)

    def find_by_message(self, ref: MessageRef) -> list[Order]:
        rows = self._connection.execute(
            """
            SELECT DISTINCT o.*
            FROM orders o
            LEFT JOIN order_posts p
              ON p.order_id = o.id AND p.chat_id = o.chat_id
            WHERE o.chat_id = ? AND (o.message_id = ? OR p.message_id = ?)
            ORDER BY line_index
            """,
            (ref.chat_id, ref.message_id, ref.message_id),
        ).fetchall()
        return [self._hydrate(_order_from_row(row)) for row in rows]

    def find_open_kok_by_name(
        self, chat_id: int, name_key: str, exclude_ids: set[int]
    ) -> list[Order]:
        placeholders = ",".join("?" for _ in exclude_ids)
        exclusion = f"AND id NOT IN ({placeholders})" if exclude_ids else ""
        params: list[object] = [chat_id, name_key, *exclude_ids]
        rows = self._connection.execute(
            f"""
            SELECT * FROM orders
            WHERE chat_id = ? AND name_key = ? AND status = 'KOK' {exclusion}
            ORDER BY id
            """,
            params,
        ).fetchall()
        return [self._hydrate(_order_from_row(row)) for row in rows]

    def set_unpaid_post_id(self, order_id: int, post_id: int) -> None:
        self.set_post(order_id, Topic.UNPAID, post_id)

    def set_post(self, order_id: int, topic: Topic, message_id: int) -> None:
        order = self._get_by_id(order_id)
        self._connection.execute(
            """
            INSERT INTO order_posts (order_id, chat_id, topic, message_id)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(order_id, topic) DO UPDATE SET message_id = excluded.message_id
            """,
            (order_id, order.ref.chat_id, topic.value, message_id),
        )
        if topic == Topic.UNPAID:
            self._connection.execute(
                "UPDATE orders SET unpaid_post_id = ? WHERE id = ?",
                (message_id, order_id),
            )
        self._connection.commit()

    def clear_post(self, order_id: int, topic: Topic) -> None:
        self._connection.execute(
            "DELETE FROM order_posts WHERE order_id = ? AND topic = ?",
            (order_id, topic.value),
        )
        if topic == Topic.UNPAID:
            self._connection.execute(
                "UPDATE orders SET unpaid_post_id = NULL WHERE id = ?",
                (order_id,),
            )
        self._connection.commit()

    def apply(self, transitions: list[Transition]) -> list[Order]:
        try:
            for transition in transitions:
                self._connection.execute(
                    """
                    UPDATE orders
                    SET status = ?, prepaid_usd_cents = COALESCE(?, prepaid_usd_cents),
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        transition.new_status.value,
                        (
                            usd_to_cents(transition.prepaid_usd)
                            if transition.prepaid_usd is not None
                            else None
                        ),
                        _iso(transition.occurred_at),
                        transition.order_id,
                    ),
                )
                self._connection.execute(
                    """
                    INSERT INTO order_events
                      (order_id, event, actor_id, actor_name, created_at,
                       cash_delta_usd_cents, related_order_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        transition.order_id,
                        transition.event.value,
                        transition.actor.user_id,
                        transition.actor.display_name,
                        _iso(transition.occurred_at),
                        usd_to_cents(transition.cash_delta_usd),
                        transition.related_order_id,
                    ),
                )
            self._connection.commit()
        except Exception:
            self._connection.rollback()
            raise
        return [self._hydrate(self._get_by_id(item.order_id)) for item in transitions]

    def sum_cash(self, start_utc: datetime, end_utc: datetime) -> CashSummary:
        start = _iso(start_utc)
        end = _iso(end_utc)
        rows = self._connection.execute(
            """
            SELECT event,
                   COALESCE(SUM(cash_delta_usd_cents), 0) AS total_cents,
                   COALESCE(SUM(CASE WHEN cash_delta_usd_cents <> 0 THEN 1 ELSE 0 END), 0)
                     AS nonzero_count
            FROM order_events
            WHERE event IN ('PAID', 'KOK')
              AND created_at >= ?
              AND created_at < ?
            GROUP BY event
            """,
            (start, end),
        ).fetchall()
        totals = {
            row["event"]: (row["total_cents"], row["nonzero_count"]) for row in rows
        }
        paid_cents, paid_count = totals.get("PAID", (0, 0))
        kok_cents, kok_count = totals.get("KOK", (0, 0))
        return CashSummary(
            _signed_cents_to_usd(paid_cents),
            paid_count,
            _signed_cents_to_usd(kok_cents),
            kok_count,
        )

    def sum_order_range(self, ref: MessageRef) -> OrderRangeSummary:
        matched = self.find_by_message(ref)
        if not matched:
            return OrderRangeSummary(0, Decimal("0.00"), 0)

        start_order = min(
            matched,
            key=lambda order: (order.created_at, order.ref.message_id),
        )
        start_created = _iso(start_order.created_at)
        row = self._connection.execute(
            """
            SELECT
                COUNT(*) AS order_count,
                COALESCE(SUM(total_usd_cents), 0) AS total_cents,
                COALESCE(SUM(total_riel), 0) AS total_riel
            FROM orders
            WHERE chat_id = ?
              AND (
                    created_at > ?
                    OR (created_at = ? AND message_id >= ?)
              )
            """,
            (
                ref.chat_id,
                start_created,
                start_created,
                start_order.ref.message_id,
            ),
        ).fetchone()
        return OrderRangeSummary(
            order_count=row["order_count"],
            total_usd=_signed_cents_to_usd(row["total_cents"]),
            total_riel=row["total_riel"],
        )

    def update_status(
        self,
        order_id: int,
        status: OrderStatus,
        actor: Actor,
        prepaid_usd: Decimal | None = None,
    ) -> Order:
        now = _utc_now()
        self._connection.execute(
            """
            UPDATE orders
            SET status = ?, prepaid_usd_cents = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                status.value,
                usd_to_cents(prepaid_usd) if prepaid_usd is not None else None,
                now,
                order_id,
            ),
        )
        self._record_event(order_id, status.value, actor, None, now)
        self._connection.commit()
        return self._get_by_id(order_id)

    def _apply_migrations(self) -> None:
        self._connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)"
        )
        current = self._connection.execute(
            "SELECT COALESCE(MAX(version), 0) FROM schema_version"
        ).fetchone()[0]
        migration_files = sorted(_MIGRATIONS_PATH.glob("[0-9][0-9][0-9]_*.sql"))
        for migration_file in migration_files:
            version = int(migration_file.name[:3])
            if version <= current:
                continue
            self._connection.executescript(migration_file.read_text(encoding="utf-8"))
            self._connection.execute("DELETE FROM schema_version")
            self._connection.execute(
                "INSERT INTO schema_version (version) VALUES (?)", (version,)
            )
            self._connection.commit()
        self._backfill_name_keys()

    def _backfill_name_keys(self) -> None:
        rows = self._connection.execute(
            "SELECT id, name, name_key FROM orders"
        ).fetchall()
        for row in rows:
            key = normalize_name(row["name"])
            if row["name_key"] != key:
                self._connection.execute(
                    "UPDATE orders SET name_key = ? WHERE id = ?",
                    (key, row["id"]),
                )
        self._connection.commit()

    def _record_event(
        self,
        order_id: int,
        event: str,
        actor: Actor | None,
        data: dict[str, object] | None,
        created_at: str,
    ) -> None:
        self._connection.execute(
            """
            INSERT INTO order_events
                (order_id, event, actor_id, actor_name, data_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                order_id,
                event,
                actor.user_id if actor else None,
                actor.display_name if actor else None,
                json.dumps(data) if data is not None else None,
                created_at,
            ),
        )

    def _get_by_id(self, order_id: int) -> Order:
        row = self._connection.execute(
            "SELECT * FROM orders WHERE id = ?", (order_id,)
        ).fetchone()
        if row is None:
            raise RuntimeError(f"Order {order_id} disappeared during persistence")
        return self._hydrate(_order_from_row(row))

    def _hydrate(self, order: Order) -> Order:
        rows = self._connection.execute(
            "SELECT topic, message_id FROM order_posts WHERE order_id = ?",
            (order.id,),
        ).fetchall()
        order.posts = {Topic(row["topic"]): row["message_id"] for row in rows}
        order.unpaid_post_id = order.posts.get(Topic.UNPAID)
        return order


def _order_from_row(row: sqlite3.Row) -> Order:
    return Order(
        id=row["id"],
        ref=MessageRef(row["chat_id"], row["message_id"]),
        line_index=row["line_index"],
        name=row["name"],
        name_key=(
            row["name_key"] if "name_key" in row else normalize_name(row["name"])
        ),
        total_usd=cents_to_usd(row["total_usd_cents"]),
        qty=row["qty"],
        total_riel=row["total_riel"],
        remark=row["remark"],
        status=OrderStatus(row["status"]),
        prepaid_usd=(
            cents_to_usd(row["prepaid_usd_cents"])
            if row["prepaid_usd_cents"] is not None
            else None
        ),
        unpaid_post_id=row["unpaid_post_id"],
        created_at=datetime.fromisoformat(row["created_at"]),
        author=Actor(row["author_id"], row["author_name"]),
    )


def _utc_now() -> str:
    return _iso(datetime.now(UTC))


def _iso(value: datetime) -> str:
    if value.tzinfo is None:
        raise ValueError("Incoming message timestamp must be timezone-aware")
    return value.astimezone(UTC).replace(microsecond=0).isoformat()


def _signed_cents_to_usd(cents: int) -> Decimal:
    return (Decimal(cents) / 100).quantize(Decimal("0.01"))
