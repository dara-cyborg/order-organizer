# `/luy` Range Total Feature Plan

## Scope confirmed

- `/luy` is a reply command sent in the General topic.
- Reply to an order message (or a bot post that is linked to an order).
- Sum order totals from the replied-to record/message through the newest order
  currently stored in the same chat.
- Report both USD and KHR totals.
- Starting point is inclusive.
- Use original order totals, not `/paid` or `/kok` ledger cash:
  `total_usd + total_usd`, and `total_riel + total_riel`.

## Existing behavior findings

- `/paid`, `/kok`, `/total`, and `/pp` already use a
  Telegram-layer -> service -> repository -> SQL layering pattern.
- Order records are stored by `chat_id`, `message_id`, `line_index`,
  `total_usd_cents`, and `total_riel`.
- `find_by_message()` supports lookup by the source message and by live bot
  post IDs.
- General-topic messages are identified as `message_thread_id is None` or `1`.
- The existing `ALLOWED_USER_IDS` setting is the correct default authorization
  mechanism unless the team adds a more specific setting later.
- `/luy` needs no migration. It should not create, edit, delete, or change any
  posts or order statuses.
- `/pp` is already implemented in this branch, so `/luy` must remain separate
  and must not alter PP behavior.

## Proposed implementation

### 1. Domain model

- Add a small immutable range-total result model, for example:

  ```python
  @dataclass(frozen=True)
  class OrderRangeSummary:
      order_count: int
      total_usd: Decimal
      total_riel: int
  ```

- Add the model near `CashSummary` in `bot/domain/models.py`.
- Do not change parsing of order text.

### 2. Repository contract and SQL

- Add `sum_order_range(ref: MessageRef) -> OrderRangeSummary` to
  `OrderRepository`.
- Implement it in `SQLiteOrderRepository`.
- Resolve the replied-to order(s) through `find_by_message()` first.
- Establish the starting chronological boundary from the earliest matching
  order's `created_at` and `message_id`.
- Sum all orders in the same chat whose `created_at/message_id` position is
  greater than or equal to that boundary, through the latest stored order.
- Include every status (`PENDING`, `PAID`, and `KOK`) because this is an
  order-total range, not a payment-cash report.
- Include the replied-to message's all matching records if it contains multiple
  order lines.
- Count one order per stored row and format USD from cents safely.
- The SQL method owns all range calculations; no range totals are computed in
  the Telegram or service layer.

### 3. Service

- Add `async def sum_from_message(...)` or
  `def sum_from_message(ref) -> OrderRangeSummary` to `OrderService`.
- Keep it synchronous if no Telegram publisher or network operation is needed.
- Verify that `find_by_message(ref)` finds at least one order; otherwise raise
  `NoOrderFound`.
- Delegate range calculation to `repo.sum_order_range(ref)`.
- Do not call `repo.apply()`, create/edit/delete posts, or create order events.

### 4. Formatting

- Add a range-summary formatter in `bot/formatting/messages.py`, for example:
  `luy_report(summary)`.
- Use existing USD/KHR formatting helpers so output matches the bot's style.
- Suggested output shape:

  ```text
  💰 Range total
  📦 Orders: 12
  💵 Total: $145.50
  💴 Total: 590,000៛
  ```

- Add no text in the handler. All user-visible text remains in
  `formatting/messages.py`.

### 5. Telegram handler

- Add `on_luy(update, context)` in `telegram_layer/handlers.py`.
- Require `ALLOWED_USER_IDS` authorization, matching existing order commands.
- Require the command itself to be in the General topic.
- Require a reply and reject topic-creation/system replies.
- Call `sum_from_message` using `reply.chat_id` and
  `reply.message_id`.
- Reply in the same thread/topic.
- Convert `NoOrderFound` to the existing `error_not_found()` text.
- Register `CommandHandler("luy", on_luy)` in `main.py`.

### 6. Tests

Add focused unit and repository tests:

- Reply-to-first-order-to-end returns inclusive USD, KHR, and order count.
- Range includes PENDING, PAID, and KOK orders.
- Orders earlier than the start are excluded.
- Messages later than the start are included.
- Starting from a later message excludes all earlier records.
- Replied-to message containing multiple records includes every record in that
  starting message.
- Reply to no order returns `NoOrderFound`.
- `/luy` sent outside General is rejected or ignored consistently.
- Unauthorized users receive `error_not_authorized()`.
- `/luy` does not call status, post, delete, or event operations.
- `/luy` after `/paid`, `/kok`, or `/pp` produces the same order-range result.
- Empty range returns zeroes and zero count.

## Verification

Run the smallest relevant test set first:

```powershell
pytest tests/test_sqlite_repo.py tests/test_order_service.py tests/test_messages.py tests/test_telegram_layer.py
pytest
ruff check .
black --check .
```

## Risks and invariants

- Do not interpret the range with `/total` payment-event data.
- Do not sum prepaid values or exchange/mixed-currency equivalents.
- Do not mutate `orders`, `order_events`, or `order_posts`.
- Do not depend on Telegram message IDs alone across different chats.
- Preserve existing `/paid`, `/kok`, `/total`, and `/pp` behavior.
