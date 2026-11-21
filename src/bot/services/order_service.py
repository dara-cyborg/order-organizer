from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from ..domain.errors import AlreadyPaid, NoOrderFound, PrepaidExceedsTotal, PublishError
from ..domain.ledger import plan_kok, plan_paid
from ..domain.models import (
    Actor,
    IncomingMessage,
    MessageRef,
    Order,
    OrderRangeSummary,
    OrderStatus,
    Topic,
)
from ..domain.money import parse_usd
from ..domain.parser import parse_message_text
from ..domain.rules import can_mark_kok, can_mark_paid
from ..ports import MessageFormatter, OrderRepository, Publisher

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OrderPolicy:
    delete_unpaid_on_move: bool = True
    delete_kok_on_paid: bool = True
    settle_kok_by_name: bool = True
    on_delete_fail: str = "edit"
    pp_enabled: bool = True


class OrderService:
    def __init__(
        self,
        repo: OrderRepository,
        publisher: Publisher,
        fmt: MessageFormatter,
        policy: OrderPolicy | None = None,
    ) -> None:
        self._repo = repo
        self._publisher = publisher
        self._fmt = fmt
        self._policy = policy or OrderPolicy()

    def sum_from_message(self, ref: MessageRef) -> OrderRangeSummary:
        if not self._orders_or_raise(ref):
            raise NoOrderFound(f"No order found for {ref}")
        return self._repo.sum_order_range(ref)

    async def register_message(self, msg: IncomingMessage) -> list[Order]:
        registered: list[Order] = []
        for line in parse_message_text(msg.text):
            order = self._repo.upsert_order(msg, line)
            registered.append(order)
            if order.status != OrderStatus.PENDING:
                continue
            text = self._fmt.unpaid_post(order)
            try:
                if order.unpaid_post_id is None:
                    post_id = await self._publisher.post(Topic.UNPAID, text)
                    logger.info(
                        "Unpaid post created order_id=%s post_id=%s", order.id, post_id
                    )
                    if hasattr(self._repo, "set_post"):
                        self._repo.set_post(order.id, Topic.UNPAID, post_id)
                    else:
                        self._repo.set_unpaid_post_id(order.id, post_id)
                    logger.info(
                        "Unpaid post saved order_id=%s post_id=%s", order.id, post_id
                    )
                else:
                    await self._publisher.edit(Topic.UNPAID, order.unpaid_post_id, text)
            except Exception:
                logger.exception("Failed to publish unpaid order %s", order.id)
            if self._policy.pp_enabled and line.pp and Topic.PP not in order.posts:
                await self._create_pp_post(order)
        return registered

    async def add_to_pp(
        self, ref: MessageRef, actor: Actor, occurred_at: datetime
    ) -> list[tuple[Order, bool]]:
        orders = self._orders_or_raise(ref)
        if not self._policy.pp_enabled:
            return [(order, False) for order in orders]
        results = []
        for order in orders:
            if Topic.PP in order.posts:
                results.append((order, False))
                continue
            try:
                post_id = await self._publisher.post(Topic.PP, self._fmt.pp_post(order))
                set_post = getattr(self._repo, "set_post", None)
                if set_post is not None:
                    set_post(order.id, Topic.PP, post_id)
                order.posts[Topic.PP] = post_id
                results.append((order, True))
            except Exception:
                logger.exception("Failed to publish PP order %s", order.id)
                results.append((order, False))
        return results

    async def mark_paid(
        self,
        ref: MessageRef,
        actor: Actor,
        occurred_at: datetime | None = None,
    ) -> list[Order]:
        orders = self._orders_or_raise(ref)
        logger.debug(
            "mark_paid matched orders=%s", [(o.id, o.status, o.posts) for o in orders]
        )
        eligible = [order for order in orders if order.status != OrderStatus.PAID]
        if not eligible:
            raise AlreadyPaid("All matched orders are already paid")
        updated: list[Order] = []
        for order in eligible:
            if not can_mark_paid(order.status):
                continue
            settled = self._settled_by_name(order, orders)
            transitions = plan_paid(
                order,
                settled,
                actor,
                occurred_at or datetime.now(UTC),
            )
            applied = self._apply(transitions)
            changed = applied[0]
            updated.append(changed)
            succeeded = await self._publish_status(
                Topic.PAID, self._fmt.paid_post(changed), changed.id
            )
            logger.debug(
                "Before unpaid cleanup order_id=%s delete_policy=%s post_succeeded=%s",
                changed.id,
                self._policy.delete_unpaid_on_move,
                succeeded,
            )
            if succeeded and self._policy.delete_unpaid_on_move:
                await self.remove_post(changed, Topic.UNPAID, Topic.PAID)
            if succeeded and self._policy.delete_kok_on_paid:
                for settled in applied[1:]:
                    await self.remove_post(settled, Topic.KOK, Topic.PAID)
            for synced in applied:
                await self._sync_pp_post(synced)
        return updated

    async def mark_kok(
        self,
        ref: MessageRef,
        prepaid_raw: str | None,
        actor: Actor,
        occurred_at: datetime | None = None,
    ) -> list[Order]:
        prepaid = parse_usd(prepaid_raw) if prepaid_raw is not None else None
        orders = self._orders_or_raise(ref)
        logger.debug(
            "mark_kok matched orders=%s", [(o.id, o.status, o.posts) for o in orders]
        )
        eligible = [order for order in orders if order.status != OrderStatus.PAID]
        if not eligible:
            raise AlreadyPaid("All matched orders are already paid")
        updated: list[Order] = []
        for order in eligible:
            if not can_mark_kok(order.status):
                continue
            if prepaid is not None and prepaid > order.total_usd:
                logger.warning("Prepaid exceeds total for order %s", order.id)
                continue
            changed = self._apply(
                plan_kok(order, prepaid, actor, occurred_at or datetime.now(UTC))
            )[0]
            updated.append(changed)
            succeeded = await self._publish_status(
                Topic.KOK, self._fmt.kok_post(changed), changed.id
            )
            logger.debug(
                "Before unpaid cleanup order_id=%s delete_policy=%s post_succeeded=%s",
                changed.id,
                self._policy.delete_unpaid_on_move,
                succeeded,
            )
            if succeeded and self._policy.delete_unpaid_on_move:
                await self.remove_post(changed, Topic.UNPAID, Topic.KOK)
            await self._sync_pp_post(changed)
        if not updated and prepaid is not None:
            raise PrepaidExceedsTotal("Prepaid exceeds every matched order total")
        return updated

    def _settled_by_name(self, order: Order, matched: list[Order]) -> list[Order]:
        if not self._policy.settle_kok_by_name:
            return []
        finder = getattr(self._repo, "find_open_kok_by_name", None)
        if finder is None:
            return []
        name_key = order.name_key or " ".join(order.name.split()).casefold()
        return finder(order.ref.chat_id, name_key, {item.id for item in matched})

    def _orders_or_raise(self, ref: MessageRef) -> list[Order]:
        orders = self._repo.find_by_message(ref)
        if not orders:
            raise NoOrderFound(f"No order found for {ref}")
        return orders

    def _apply(self, transitions):
        if hasattr(self._repo, "apply"):
            return self._repo.apply(transitions)
        return [
            self._repo.update_status(
                item.order_id,
                item.new_status,
                item.actor,
                prepaid_usd=item.prepaid_usd,
            )
            for item in transitions
        ]

    async def _publish_status(self, topic: Topic, text: str, order_id: int) -> bool:
        try:
            await self._publisher.post(topic, text)
            return True
        except Exception:
            logger.exception("Failed to publish status for order %s", order_id)
            return False

    async def _create_pp_post(self, order: Order) -> None:
        try:
            post_id = await self._publisher.post(Topic.PP, self._fmt.pp_post(order))
            set_post = getattr(self._repo, "set_post", None)
            if set_post is not None:
                set_post(order.id, Topic.PP, post_id)
            order.posts[Topic.PP] = post_id
        except Exception:
            logger.exception("Failed to publish PP order %s", order.id)

    async def _sync_pp_post(self, order: Order) -> None:
        post_id = order.posts.get(Topic.PP)
        if post_id is None:
            return
        try:
            await self._publisher.edit(Topic.PP, post_id, self._fmt.pp_post(order))
        except Exception:
            logger.exception("Failed to sync PP order %s", order.id)

    async def remove_post(self, order: Order, topic: Topic, moved_to: Topic) -> None:
        post_id = order.posts.get(topic)
        if post_id is None and topic == Topic.UNPAID:
            post_id = order.unpaid_post_id
        logger.debug("remove_post topic=%s post_id=%s", topic.value, post_id)
        if post_id is None:
            logger.debug("remove_post has no post_id; returning")
            return
        delete = getattr(self._publisher, "delete", None)
        if delete is None:
            logger.debug("Publisher has no delete method; returning")
            return
        try:
            logger.debug("Deleting post topic=%s post_id=%s", topic.value, post_id)
            await delete(topic, post_id)
            clear_post = getattr(self._repo, "clear_post", None)
            if clear_post is not None:
                clear_post(order.id, topic)
        except PublishError:
            logger.exception(
                "Failed to delete post topic=%s post_id=%s", topic.value, post_id
            )
            if self._policy.on_delete_fail == "edit":
                try:
                    await self._publisher.edit(
                        topic,
                        post_id,
                        self._fmt.moved_notice(order, moved_to),
                    )
                except PublishError:
                    logger.exception(
                        "Failed to edit moved post topic=%s post_id=%s",
                        topic.value,
                        post_id,
                    )
