import asyncio
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from bot.domain.errors import (
    AlreadyPaid,
    InvalidAmount,
    NoOrderFound,
    PrepaidExceedsTotal,
    PublishError,
)
from bot.domain.models import (
    Actor,
    IncomingMessage,
    MessageRef,
    Order,
    OrderRangeSummary,
    OrderStatus,
    Topic,
)
from bot.services.order_service import OrderPolicy, OrderService

ACTOR = Actor(7, "Staff")


class FakeRepo:
    def __init__(self) -> None:
        self.orders: dict[int, Order] = {}
        self.next_id = 1
        self.next_post_id = 100

    def upsert_order(self, msg: IncomingMessage, line) -> Order:
        key = (msg.ref.chat_id, msg.ref.message_id, line.line_index)
        for order in self.orders.values():
            if (order.ref.chat_id, order.ref.message_id, order.line_index) == key:
                if order.status == OrderStatus.PENDING:
                    order.name = line.name
                    order.total_usd = line.total_usd
                    order.qty = line.qty
                    order.total_riel = line.total_riel
                    order.remark = line.remark
                return order
        order = Order(
            id=self.next_id,
            ref=msg.ref,
            line_index=line.line_index,
            name=line.name,
            total_usd=line.total_usd,
            qty=line.qty,
            total_riel=line.total_riel,
            remark=line.remark,
            status=OrderStatus.PENDING,
            prepaid_usd=None,
            unpaid_post_id=None,
            created_at=msg.sent_at,
            author=msg.author,
        )
        self.orders[self.next_id] = order
        self.next_id += 1
        return order

    def find_by_message(self, ref: MessageRef) -> list[Order]:
        return [
            order
            for order in self.orders.values()
            if order.ref == ref
            or order.unpaid_post_id == ref.message_id
            or ref.message_id in order.posts.values()
        ]

    def sum_order_range(self, ref: MessageRef) -> OrderRangeSummary:
        matched = self.find_by_message(ref)
        if not matched:
            return OrderRangeSummary(0, Decimal("0"), 0)
        start_message = min(order.ref.message_id for order in matched)
        ranged = [
            order
            for order in self.orders.values()
            if order.ref.chat_id == ref.chat_id
            and order.ref.message_id >= start_message
        ]
        return OrderRangeSummary(
            len(ranged),
            sum((order.total_usd for order in ranged), Decimal("0")),
            sum(order.total_riel for order in ranged),
        )

    def set_unpaid_post_id(self, order_id: int, post_id: int) -> None:
        self.orders[order_id].unpaid_post_id = post_id

    def set_post(self, order_id: int, topic: Topic, post_id: int) -> None:
        self.orders[order_id].posts[topic] = post_id
        if topic == Topic.UNPAID:
            self.orders[order_id].unpaid_post_id = post_id

    def update_status(
        self, order_id: int, status: OrderStatus, actor: Actor, prepaid_usd=None
    ) -> Order:
        order = self.orders[order_id]
        order.status = status
        order.prepaid_usd = prepaid_usd
        return order


class FakePublisher:
    def __init__(self) -> None:
        self.posts: list[tuple[Topic, str]] = []
        self.edits: list[tuple[Topic, int, str]] = []
        self.deletes: list[tuple[Topic, int]] = []
        self.fail_delete = False

    async def post(self, topic: Topic, text: str) -> int:
        self.posts.append((topic, text))
        post_id = 1000 + len(self.posts)
        return post_id

    async def edit(self, topic: Topic, message_id: int, text: str) -> None:
        self.edits.append((topic, message_id, text))

    async def delete(self, topic: Topic, message_id: int) -> None:
        if self.fail_delete:
            raise PublishError("delete failed")
        self.deletes.append((topic, message_id))


class FakeFormatter:
    def unpaid_post(self, order: Order) -> str:
        return f"unpaid:{order.name}"

    def paid_post(self, order: Order) -> str:
        return f"paid:{order.name}"

    def kok_post(self, order: Order) -> str:
        return f"kok:{order.name}:{order.prepaid_usd}"

    def pp_post(self, order: Order) -> str:
        return f"pp:{order.name}:{order.status.value}"

    def moved_notice(self, order: Order, topic: Topic) -> str:
        return f"moved:{order.name}:{topic.value}"


def _message(text: str) -> IncomingMessage:
    return IncomingMessage(
        MessageRef(-100, 42),
        text,
        datetime(2026, 10, 27, 5, tzinfo=UTC),
        ACTOR,
    )


def _service() -> tuple[OrderService, FakeRepo, FakePublisher]:
    repo = FakeRepo()
    publisher = FakePublisher()
    return OrderService(repo, publisher, FakeFormatter()), repo, publisher


def test_registers_each_record_and_is_idempotent() -> None:
    service, repo, publisher = _service()
    message = _message("A=10$=1=1000\nB=20$=2=2000")

    first = asyncio.run(service.register_message(message))
    asyncio.run(service.register_message(message))

    assert [order.name for order in first] == ["A", "B"]
    assert len(repo.orders) == 2
    assert len(publisher.posts) == 2
    assert len(publisher.edits) == 2


def test_pp_remark_registers_and_syncs_after_paid() -> None:
    service, repo, publisher = _service()

    asyncio.run(service.register_message(_message("A=10$=1=1000 pp")))
    asyncio.run(service.mark_paid(MessageRef(-100, 42), ACTOR))

    assert repo.orders[1].posts[Topic.PP] == 1002
    assert publisher.posts[1] == (Topic.PP, "pp:A:PENDING")
    assert publisher.edits[-1] == (Topic.PP, 1002, "pp:A:PAID")


def test_mark_paid_updates_all_records_and_publishes_each() -> None:
    service, _repo, publisher = _service()
    asyncio.run(service.register_message(_message("A=10$=1=1000\nB=20$=2=2000")))

    updated = asyncio.run(service.mark_paid(MessageRef(-100, 42), ACTOR))

    assert [order.status for order in updated] == [OrderStatus.PAID, OrderStatus.PAID]
    assert [topic for topic, _ in publisher.posts[2:]] == [Topic.PAID, Topic.PAID]


def test_mark_kok_supports_prepaid_and_rejects_excess() -> None:
    service, _repo, publisher = _service()
    asyncio.run(service.register_message(_message("A=10$=1=1000")))

    updated = asyncio.run(service.mark_kok(MessageRef(-100, 42), "5$", ACTOR))

    assert updated[0].status == OrderStatus.KOK
    assert updated[0].prepaid_usd == Decimal(5)
    assert publisher.posts[-1][0] == Topic.KOK

    with pytest.raises(PrepaidExceedsTotal):
        asyncio.run(service.mark_kok(MessageRef(-100, 42), "999$", ACTOR))


def test_domain_errors_are_preserved() -> None:
    service, _, _ = _service()
    with pytest.raises(NoOrderFound):
        asyncio.run(service.mark_paid(MessageRef(-100, 999), ACTOR))
    with pytest.raises(InvalidAmount):
        asyncio.run(service.mark_kok(MessageRef(-100, 42), "abc", ACTOR))


def test_paid_orders_are_rejected() -> None:
    service, _, _ = _service()
    asyncio.run(service.register_message(_message("A=10$=1=1000")))
    asyncio.run(service.mark_paid(MessageRef(-100, 42), ACTOR))

    with pytest.raises(AlreadyPaid):
        asyncio.run(service.mark_paid(MessageRef(-100, 42), ACTOR))


def test_paid_deletes_unpaid_post_after_paid_post_succeeds() -> None:
    service, repo, publisher = _service()
    asyncio.run(service.register_message(_message("A=10$=1=1000")))

    asyncio.run(service.mark_paid(MessageRef(-100, 42), ACTOR))

    assert publisher.posts[-1][0] == Topic.PAID
    assert publisher.deletes == [(Topic.UNPAID, 1001)]
    assert repo.orders[1].status == OrderStatus.PAID


def test_kok_deletes_unpaid_post_after_kok_post_succeeds() -> None:
    service, _, publisher = _service()
    asyncio.run(service.register_message(_message("A=10$=1=1000")))

    asyncio.run(service.mark_kok(MessageRef(-100, 42), "5$", ACTOR))

    assert publisher.posts[-1][0] == Topic.KOK
    assert publisher.deletes == [(Topic.UNPAID, 1001)]


def test_delete_failure_uses_edit_fallback() -> None:
    service, _, publisher = _service()
    publisher.fail_delete = True
    asyncio.run(service.register_message(_message("A=10$=1=1000")))

    asyncio.run(service.mark_paid(MessageRef(-100, 42), ACTOR))

    assert publisher.edits[-1] == (Topic.UNPAID, 1001, "moved:A:PAID")


def test_delete_can_be_disabled_by_policy() -> None:
    repo = FakeRepo()
    publisher = FakePublisher()
    service = OrderService(
        repo,
        publisher,
        FakeFormatter(),
        OrderPolicy(delete_unpaid_on_move=False),
    )
    asyncio.run(service.register_message(_message("A=10$=1=1000")))

    asyncio.run(service.mark_paid(MessageRef(-100, 42), ACTOR))

    assert publisher.deletes == []


def test_paid_reply_to_unpaid_bot_post_also_deletes_it() -> None:
    service, _, publisher = _service()
    asyncio.run(service.register_message(_message("A=10$=1=1000")))

    asyncio.run(service.mark_paid(MessageRef(-100, 1001), ACTOR))

    assert publisher.deletes == [(Topic.UNPAID, 1001)]


def test_sum_from_message_returns_range_without_mutating_orders() -> None:
    service, repo, publisher = _service()
    asyncio.run(
        service.register_message(
            IncomingMessage(
                MessageRef(-100, 41),
                "A=10$=1=1000",
                datetime(2026, 10, 27, 6, tzinfo=UTC),
                ACTOR,
            )
        )
    )

    summary = service.sum_from_message(MessageRef(-100, 41))

    assert summary.order_count == 1
    assert summary.total_usd == Decimal(10)
    assert summary.total_riel == 1000
    assert repo.orders[1].status == OrderStatus.PENDING
    assert publisher.posts


def test_sum_from_message_rejects_unknown_reply() -> None:
    service, _, _ = _service()

    with pytest.raises(NoOrderFound):
        service.sum_from_message(MessageRef(-100, 999))
