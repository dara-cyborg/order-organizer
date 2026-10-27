# Telegram Order Bot — Design & Build Spec v1.1 (for GitHub Copilot)

> **How to use this file:** Put it in the repo root. Tell Copilot: *"Follow TELEGRAM_ORDER_BOT_SPEC.md. Implement one build step at a time, in order. Do not break the Golden Rules."*

### Changelog
- **v1.1** — (1) UNPAID post is deleted when `/paid` or `/kok` moves the order; (2) KOK post is deleted when `/paid` settles it (same record or same name); (3) new `/total` command reports real money received in the bank per day. Database now has an **event ledger with cash amounts**, an `order_posts` table, and `name_key`.
- **v1.0** — original design.

> **Already built v1.0?** Add migration `002_v1_1.sql`: create `order_posts` and copy each non-null `orders.unpaid_post_id` into it with `topic='UNPAID'`; add `orders.name_key` (backfill with `lower(trim(name))` then re-normalise in Python); add `order_events.cash_delta_usd_cents` and `related_order_id`; add the new indexes. Never edit `001`.

---

## 1. What the bot does

A Telegram **forum group** (topics enabled) has these topics:

| Role (code name) | Topic name | Purpose |
|---|---|---|
| `GENERAL` | General | Staff type orders here. Bot **reads** it. |
| `UNPAID` | ភ្ញៀវមិនទាន់ pay លុយ | Bot auto-posts every valid order here. Post is **removed** once the order is moved. |
| `PAID` | ភ្ញៀវ pay លុយហើយ | Bot posts when someone replies `/paid`. |
| `KOK` | ភ្ញៀវទុកអីវ៉ាន់ | Bot posts when someone replies `/kok`. Post is **removed** once the order is paid. |

### 1.1 Input format (one record per line)

```
Name=$total=qty=total_in_riel optional_remark
```

Real examples that **must** parse:

```
Rin channvontey:26$=6=106000 no deli
jenzxy Roth=9.5$=2=38000
Borann Ouch =18.5$=5=75500
Srey neang =12$=3=49000
Sopha dy =5.5$=1=225000
```

Observed quirks the parser must tolerate:

- `:` **or** `=` after the name (`Rin channvontey:26$`).
- Spaces before/after separators (`Borann Ouch =18.5$`).
- `$` after the number (`26$`) — also accept before (`$26`).
- Decimals in USD (`9.5$`), thousands commas in riel (`106,000`).
- Remark is everything after the riel number (optional).
- A message can contain **several lines** (several records) and **non-record lines** (e.g. `❤️❤️`). Non-matching lines are silently ignored.

### 1.2 Behaviours

1. **Auto-register:** every valid line in a General-topic message → saved to DB (status `PENDING`) → bot posts a summary to `UNPAID` topic.
2. **`/paid`** sent as a **reply** to an order message → status `PAID` → bot posts to `PAID` topic:
   `Name, Qty, Total USD, Total Riel, Date`.
3. **`/kok [amount]`** sent as a **reply** to an order message → status `KOK` → bot posts to `KOK` topic:
   `Name, Qty, Prepaid USD (only if given), Total USD, Date`.
   Examples: `/kok` · `/kok 5$` · `/kok 5` · `/kok $5.5`.
4. **Date in posts** = the date the order message was sent, in the configured timezone, format `DD/MM/YYYY`.
5. If the replied message contains multiple records, the command applies to **all eligible records** in that message; one post per record.
6. Editing an order message in Telegram updates its records (upsert) while they are still `PENDING`.
7. **(v1.1) Remove from UNPAID:** after `/paid` or `/kok` successfully posts to its topic, the bot **deletes its own post in UNPAID**. Only the Telegram *message* is deleted — the order row and its history stay in the database.
8. **(v1.1) Remove from KOK on `/paid`:** when an order is paid, the bot deletes the related post(s) in KOK:
   - **Same record** (KOK → PAID): delete that order's KOK post.
   - **Same name** (`SETTLE_KOK_BY_NAME`): if another record with the same normalised name is currently `KOK`, delete its KOK post too and close it (see §4.4). Rationale: customer left goods and prepaid earlier; the new paid line is the final bill.
9. **(v1.1) `/total` — real money received in the bank:**
   - `/paid` counts the **money actually received** at that moment: full price (or the remaining balance if a prepaid was already counted).
   - `/kok 5$` counts the **prepaid amount** transferred.
   - `/total` → today · `/total ytd` → **yesterday** (not year-to-date; this is intentional) · `/total dd-mm-yy` → that date (also accept `dd-mm-yyyy`, and `/` or `.` as separators).
   - The date used is **the day the `/paid` or `/kok` command was sent** (bank-transfer day), in the configured timezone — not the order date.

---

## 2. Golden Rules ("change one thing does not break another")

1. **One-way dependencies.** `telegram_layer → services → domain`, and `services → ports (interfaces)`. Never the reverse. `domain/` imports **nothing** from this project except itself and stdlib. `storage/` may import `domain/` only.
2. **Telegram types stay in `telegram_layer/`.** No `Update`, `Message`, `Context` outside that folder. Convert to plain dataclasses at the boundary.
3. **SQL stays in `storage/`.** No SQL strings anywhere else.
4. **Regex stays in `domain/parser.py`** (and the date regex in `domain/dates.py`). No parsing logic anywhere else.
5. **All user-visible text stays in `formatting/messages.py`.**
6. **All config stays in `config.py`** (read from `.env` once, passed in via DI). No `os.getenv` elsewhere. No hard-coded chat/topic IDs. Services receive a small `OrderPolicy` object, **not** `Settings`.
7. **Topics are referred to by enum (`Topic.PAID`), never by ID or name.** Only `telegram_layer/publisher.py` maps enum → thread ID.
8. **Services depend on interfaces (`Protocol`), not implementations.**
9. **Pure functions where possible.** Parser, dates, ledger, rules, formatter: input → output, no I/O, no hidden clock (pass `now`/`occurred_at` in).
10. **Money is `Decimal` (USD) and `int` (riel).** Never `float`. DB stores USD as integer cents.
11. **Handlers are thin** (~20 lines): extract → call one service method → reply.
12. **Every module gets tests** before moving to the next build step.
13. **(v1.1) Cash is only ever read from the ledger.** `/total` sums `order_events.cash_delta_usd_cents`. It never recomputes money from `orders.status` or `total_usd`. Cash amounts are decided in exactly one place: `domain/ledger.py`.
14. **(v1.1) State change + ledger event are one atomic DB transaction** (`repo.apply(...)`). Telegram posting/deleting happens **after** commit and may fail without corrupting data.
15. **(v1.1) Delete last.** Post the new message first; delete old posts only after the new post succeeded. A Telegram failure must never lose the visible record.
16. **(v1.1) Each feature has a flag** (`DELETE_UNPAID_ON_MOVE`, `DELETE_KOK_ON_PAID`, `SETTLE_KOK_BY_NAME`). Turning one off must not affect the others.

---

## 3. Project structure

```
telegram-order-bot/
├─ .env.example
├─ requirements.txt
├─ README.md
├─ TELEGRAM_ORDER_BOT_SPEC.md
├─ src/bot/
│  ├─ main.py                  # composition root: build objects, wire, run
│  ├─ config.py                # Settings dataclass loaded from .env
│  ├─ domain/
│  │  ├─ models.py             # Order, ParsedLine, Transition, CashSummary, enums
│  │  ├─ parser.py             # parse_message_text(text) -> list[ParsedLine]
│  │  ├─ money.py              # parse_usd("5$") -> Decimal ; helpers
│  │  ├─ names.py              # normalize_name() -> name_key
│  │  ├─ dates.py              # parse_total_arg(), day_bounds_utc()
│  │  ├─ rules.py              # status rules + prepaid validation
│  │  ├─ ledger.py             # plan_paid(), plan_kok() -> list[Transition] (cash logic)
│  │  └─ errors.py             # domain exceptions
│  ├─ ports.py                 # OrderRepository, Publisher (Protocols)
│  ├─ services/
│  │  ├─ order_service.py      # register_message / mark_paid / mark_kok
│  │  └─ report_service.py     # daily_total(day)
│  ├─ formatting/
│  │  └─ messages.py           # pure functions -> str (all texts here)
│  ├─ storage/
│  │  ├─ sqlite_repo.py        # implements OrderRepository
│  │  └─ migrations/001_init.sql
│  └─ telegram_layer/
│     ├─ handlers.py           # thin handlers (text, /paid, /kok, /total, /topicid)
│     ├─ publisher.py          # implements Publisher (Topic -> thread id)
│     └─ adapters.py           # telegram Message -> plain dataclasses
└─ tests/
   ├─ test_parser.py
   ├─ test_money.py
   ├─ test_names.py
   ├─ test_dates.py
   ├─ test_rules.py
   ├─ test_ledger.py
   ├─ test_messages.py
   ├─ test_order_service.py    # in-memory fakes of the ports
   ├─ test_report_service.py
   └─ test_sqlite_repo.py
```

---

## 4. Data flow

### 4.1 New order message
```
Telegram update (message in GENERAL topic)
  → handlers.on_text            (ignore bots, ignore non-GENERAL topic)
  → adapters.to_incoming()      (plain IncomingMessage)
  → OrderService.register_message(incoming)
        → parser.parse_message_text(text)                     [pure]
        → for each ParsedLine:
              order = repo.upsert_order(...)                  [storage; writes CREATED/EDITED event, cash 0]
              if order.status == PENDING:
                  text = messages.unpaid_post(order)
                  post_id = publisher.post(Topic.UNPAID, text)  (or publisher.edit if a post exists)
                  repo.set_post(order.id, Topic.UNPAID, post_id)
```

### 4.2 `/paid` (reply)
```
Telegram update (command /paid, has reply_to_message)
  → handlers.on_paid
  → OrderService.mark_paid(ref, actor, occurred_at=message.date)
     for each order found by repo.find_by_message(ref):
        1. rules.ensure_can_pay(order)                         [PAID → AlreadyPaid]
        2. kok_matches = repo.find_open_kok_by_name(chat_id, order.name_key,
                              exclude_ids=batch_ids ∪ consumed_ids)   if policy.settle_kok_by_name
        3. transitions = ledger.plan_paid(order, kok_matches, actor, occurred_at)   [pure]
        4. repo.apply(transitions)                             [ATOMIC: status + events + cash]
        5. new_id = publisher.post(Topic.PAID, messages.paid_post(order))
           repo.set_post(order.id, Topic.PAID, new_id)
        6. cleanup (only if step 5 succeeded):
              remove_post(order, Topic.UNPAID)                 if policy.delete_unpaid_on_move
              remove_post(order, Topic.KOK)                    if policy.delete_kok_on_paid
              for k in kok_matches: remove_post(k, Topic.KOK)  if policy.delete_kok_on_paid
```

### 4.3 `/kok [amount]` (reply)
```
  → handlers.on_kok  (args → raw string or None)
  → OrderService.mark_kok(ref, prepaid_raw, actor, occurred_at)
     for each order:
        1. prepaid = money.parse_usd(prepaid_raw) if given        [InvalidAmount]
        2. rules.ensure_can_kok(order); rules.ensure_prepaid_ok(order, prepaid)
        3. transitions = ledger.plan_kok(order, prepaid, actor, occurred_at)   [pure]
        4. old_kok_id = order.posts.get(Topic.KOK)                 # re-/kok replaces its post
        5. repo.apply(transitions)
        6. new_id = publisher.post(Topic.KOK, messages.kok_post(order))
           repo.set_post(order.id, Topic.KOK, new_id)
        7. cleanup: remove_post(order, Topic.UNPAID) if policy.delete_unpaid_on_move
                    delete old_kok_id (if any) via publisher.delete
```

### 4.4 Status state machine (`domain/rules.py`)
```
PENDING ──/paid──▶ PAID   (final)
PENDING ──/kok───▶ KOK
KOK     ──/kok───▶ KOK    (allowed: update prepaid amount, replaces KOK post)
KOK     ──/paid──▶ PAID   (same record)
KOK(X)  ──/paid on another record Y with same name_key──▶ X becomes PAID via SETTLED event (cash 0)
PAID    ──anything──▶ rejected ("already paid")
```

### 4.5 `/total [arg]` (not a reply; any topic)
```
  → handlers.on_total (args)
      today_local = message.date converted to TIMEZONE .date()
      day = dates.parse_total_arg(arg, today_local)            [pure; InvalidDate]
  → ReportService.daily_total(day)
        start, end = dates.day_bounds_utc(day, tz)             [pure]
        summary = repo.sum_cash(start, end)                    [CashSummary]
  → handler replies in the same topic with messages.total_report(summary, day)
```

### 4.6 `remove_post(order, topic)` — shared helper in `OrderService`
```
post_id = order.posts.get(topic); if None → return
try  publisher.delete(topic, post_id)         → repo.clear_post(order.id, topic)
except PublishError:
     if policy.on_delete_fail == "edit":
          try publisher.edit(topic, post_id, messages.moved_notice(order, topic))
              → repo.clear_post(...)
          except PublishError: log warning (row kept so a future cleanup job can retry)
     else: log warning
```
It never raises to the caller.

---

## 5. Domain definitions (reference code — keep signatures)

### 5.1 `domain/models.py`
```python
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum

class OrderStatus(str, Enum):
    PENDING = "PENDING"; PAID = "PAID"; KOK = "KOK"

class Topic(str, Enum):
    GENERAL = "GENERAL"; UNPAID = "UNPAID"; PAID = "PAID"; KOK = "KOK"

class EventType(str, Enum):
    CREATED = "CREATED"; EDITED = "EDITED"
    PAID = "PAID"; KOK = "KOK"; SETTLED = "SETTLED"

@dataclass(frozen=True)
class MessageRef:
    chat_id: int
    message_id: int

@dataclass(frozen=True)
class Actor:
    user_id: int
    display_name: str

@dataclass(frozen=True)
class ParsedLine:
    line_index: int
    name: str
    total_usd: Decimal
    qty: int
    total_riel: int
    remark: str | None

@dataclass(frozen=True)
class IncomingMessage:          # plain, Telegram-free
    ref: MessageRef
    text: str
    sent_at: datetime           # tz-aware UTC
    author: Actor

@dataclass
class Order:
    id: int
    ref: MessageRef             # source message
    line_index: int
    name: str
    name_key: str               # normalize_name(name)
    total_usd: Decimal
    qty: int
    total_riel: int
    remark: str | None
    status: OrderStatus
    prepaid_usd: Decimal | None
    created_at: datetime        # = source message time
    author: Actor
    posts: dict[Topic, int] = field(default_factory=dict)   # live bot posts per topic

@dataclass(frozen=True)
class Transition:               # one atomic ledger step
    order_id: int
    new_status: OrderStatus
    prepaid_usd: Decimal | None     # None = leave unchanged
    event: EventType
    cash_delta_usd: Decimal         # real money received at this moment (may be 0 or negative)
    actor: Actor
    occurred_at: datetime           # tz-aware UTC (command message time)
    related_order_id: int | None = None

@dataclass(frozen=True)
class CashSummary:
    paid_usd: Decimal; paid_count: int      # PAID events with cash != 0
    kok_usd: Decimal;  kok_count: int       # KOK events with cash != 0
    @property
    def total_usd(self) -> Decimal: return self.paid_usd + self.kok_usd
```

### 5.2 `domain/parser.py`
```python
import re
from decimal import Decimal
from .models import ParsedLine

_LINE_RE = re.compile(r"""
    ^\s*
    (?P<name>[^=:\n]+?)\s*[=:]\s*          # name, then '=' or ':'
    \$?\s*(?P<usd>\d+(?:\.\d+)?)\s*\$?\s*=\s*   # 26$ / $26 / 9.5$
    (?P<qty>\d+)\s*=\s*
    (?P<riel>\d[\d,]*)                     # 106000 / 106,000
    (?:\s+(?P<remark>\S.*?))?              # optional remark
    \s*$
""", re.VERBOSE)

def parse_message_text(text: str) -> list[ParsedLine]:
    """Pure. One ParsedLine per matching line; other lines ignored."""
    results: list[ParsedLine] = []
    for idx, line in enumerate(text.splitlines()):
        m = _LINE_RE.match(line)
        if not m:
            continue
        name = " ".join(m["name"].split())
        qty = int(m["qty"])
        if not name or qty < 1:
            continue
        results.append(ParsedLine(
            line_index=idx, name=name,
            total_usd=Decimal(m["usd"]), qty=qty,
            total_riel=int(m["riel"].replace(",", "")),
            remark=m["remark"].strip() if m["remark"] else None,
        ))
    return results
```

### 5.3 `domain/money.py`
```python
def parse_usd(raw: str) -> Decimal: ...
# accepts "5", "5$", "$5", "5.5$", " $ 5.50 "; raises InvalidAmount otherwise
def usd_to_cents(v: Decimal) -> int: ...
def cents_to_usd(c: int) -> Decimal: ...
```

### 5.4 `domain/names.py`
```python
def normalize_name(name: str) -> str:
    """casefold + collapse internal whitespace + strip. 'Srey  Neang ' == 'srey neang'."""
```
Exact match only (no fuzzy matching). Used to fill `orders.name_key`.

### 5.5 `domain/dates.py`
```python
import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from .errors import InvalidDate

_DATE_RE = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2}|\d{4})$")

def parse_total_arg(arg: str | None, today: date) -> date:
    """None/'today' -> today ; 'ytd'/'yesterday' -> today-1 ; 'dd-mm-yy[yy]' -> that date.
    NOTE: 'ytd' means YESTERDAY here by product decision. Do not 'fix' it to year-to-date."""
    a = (arg or "").strip().lower()
    if a in ("", "today"):
        return today
    if a in ("ytd", "yesterday"):
        return today - timedelta(days=1)
    m = _DATE_RE.match(a)
    if not m:
        raise InvalidDate(arg)
    d, mth, y = int(m[1]), int(m[2]), m[3]
    year = int(y) + 2000 if len(y) == 2 else int(y)
    try:
        return date(year, mth, d)
    except ValueError:
        raise InvalidDate(arg)

def day_bounds_utc(day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """[start, end) of that LOCAL day, expressed in UTC."""
    start = datetime.combine(day, time.min, tzinfo=tz)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=tz)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)
```

### 5.6 `domain/rules.py`
```python
def ensure_can_pay(order) -> None: ...        # PAID -> AlreadyPaid
def ensure_can_kok(order) -> None: ...        # PAID -> AlreadyPaid
def ensure_prepaid_ok(order, prepaid) -> None: ...   # prepaid <= total_usd and > 0, else PrepaidExceedsTotal / InvalidAmount
```

### 5.7 `domain/ledger.py` — the ONLY place cash amounts are decided
```python
ZERO = Decimal("0")

def plan_paid(order, settled_kok: list, actor, at) -> list[Transition]:
    own_prepaid = order.prepaid_usd or ZERO                 # already counted when /kok was used
    prior_prepaid = sum((k.prepaid_usd or ZERO for k in settled_kok), ZERO)
    cash = max(ZERO, order.total_usd - own_prepaid - prior_prepaid)   # clamp; caller logs if clamped
    main = Transition(order.id, OrderStatus.PAID, None, EventType.PAID, cash, actor, at)
    extras = [Transition(k.id, OrderStatus.PAID, None, EventType.SETTLED, ZERO, actor, at,
                         related_order_id=order.id) for k in settled_kok]
    return [main, *extras]

def plan_kok(order, prepaid: Decimal | None, actor, at) -> list[Transition]:
    new_prepaid = prepaid if prepaid is not None else order.prepaid_usd
    delta = (new_prepaid or ZERO) - (order.prepaid_usd or ZERO)      # only NEW money counts
    return [Transition(order.id, OrderStatus.KOK, new_prepaid, EventType.KOK, delta, actor, at)]
```
**Invariant (must be a test):** for an order paid in full, `Σ cash_delta` of its events (plus its settled KOK orders' events) `== total_usd`. Money is never counted twice.

### 5.8 `ports.py`
```python
from typing import Protocol
from datetime import datetime
from .domain.models import *

class OrderRepository(Protocol):
    def upsert_order(self, msg: IncomingMessage, line: ParsedLine) -> Order: ...
    def find_by_message(self, ref: MessageRef) -> list[Order]: ...     # source msg OR any live bot post id
    def find_open_kok_by_name(self, chat_id: int, name_key: str,
                              exclude_ids: set[int]) -> list[Order]: ...
    def apply(self, transitions: list[Transition]) -> list[Order]: ... # ATOMIC: status+prepaid+events
    def set_post(self, order_id: int, topic: Topic, message_id: int) -> None: ...   # upsert
    def clear_post(self, order_id: int, topic: Topic) -> None: ...
    def sum_cash(self, start_utc: datetime, end_utc: datetime) -> CashSummary: ...

class Publisher(Protocol):
    def post(self, topic: Topic, text: str) -> int: ...
    def edit(self, topic: Topic, message_id: int, text: str) -> None: ...
    def delete(self, topic: Topic, message_id: int) -> None: ...        # raises PublishError on failure
```
> If the Telegram library is async, make **both** protocols and the services async consistently. Decide once, at build step 7.

### 5.9 `domain/errors.py`
`NoOrderFound`, `AlreadyPaid`, `InvalidAmount`, `InvalidDate`, `PrepaidExceedsTotal`, `NotAuthorized`, `PublishError`.

---

## 6. Database schema (`storage/migrations/001_init.sql`)

```sql
CREATE TABLE IF NOT EXISTS orders (
  id                INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id           INTEGER NOT NULL,
  message_id        INTEGER NOT NULL,
  line_index        INTEGER NOT NULL,
  name              TEXT    NOT NULL,
  name_key          TEXT    NOT NULL,          -- normalize_name(name)
  total_usd_cents   INTEGER NOT NULL,
  qty               INTEGER NOT NULL,
  total_riel        INTEGER NOT NULL,
  remark            TEXT,
  status            TEXT    NOT NULL DEFAULT 'PENDING',
  prepaid_usd_cents INTEGER,
  author_id         INTEGER NOT NULL,
  author_name       TEXT    NOT NULL,
  created_at        TEXT    NOT NULL,          -- ISO-8601 UTC, no microseconds
  updated_at        TEXT    NOT NULL,
  UNIQUE (chat_id, message_id, line_index)
);
CREATE INDEX IF NOT EXISTS idx_orders_kok_name ON orders(chat_id, status, name_key);

-- Live bot posts. One row per (order, topic). Deleting the Telegram message clears the row,
-- NEVER the order.
CREATE TABLE IF NOT EXISTS order_posts (
  order_id   INTEGER NOT NULL REFERENCES orders(id),
  topic      TEXT    NOT NULL,                 -- UNPAID | PAID | KOK
  message_id INTEGER NOT NULL,
  PRIMARY KEY (order_id, topic)
);
CREATE INDEX IF NOT EXISTS idx_posts_msg ON order_posts(message_id);

-- Append-only ledger / audit log. Source of truth for /total.
CREATE TABLE IF NOT EXISTS order_events (
  id                   INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id             INTEGER NOT NULL REFERENCES orders(id),
  event                TEXT    NOT NULL,       -- CREATED | EDITED | PAID | KOK | SETTLED
  actor_id             INTEGER,
  actor_name           TEXT,
  cash_delta_usd_cents INTEGER NOT NULL DEFAULT 0,   -- real money received at this event
  related_order_id     INTEGER,
  data_json            TEXT,
  created_at           TEXT    NOT NULL        -- ISO-8601 UTC, = command message time
);
CREATE INDEX IF NOT EXISTS idx_events_time ON order_events(created_at, event);

CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
```
- Timestamps are stored as `datetime.isoformat()` of a UTC-aware datetime **with microseconds stripped**, so string comparison in `sum_cash` is correct.
- `sum_cash` groups `order_events` where `event IN ('PAID','KOK')` and `created_at >= start AND created_at < end`; count only rows with `cash_delta_usd_cents <> 0`.
- `apply()` runs all transitions in **one transaction**: update `orders.status/prepaid/updated_at`, insert one `order_events` row per transition. Roll back everything on error.
- Migrations are numbered SQL files applied in order at startup. **Never edit an applied migration.**
- SQLite now; Postgres later = new `postgres_repo.py` + one line in `main.py`.

---

## 7. Telegram specifics (important gotchas)

- **Library:** `python-telegram-bot` v21+ (async). Polling to start.
- **BotFather:** `/setprivacy` → **Disable**. Add the bot to the group as **admin** with permissions: **Post messages / manage topics** and **Delete messages** (v1.1 needs delete).
- **Topics:** group must have *Topics* enabled. Send with `message_thread_id=<topic id>`. General = no thread id (treat `None` or `1` as General; verify with `/topicid`).
- **Find topic IDs:** admin-only `/topicid` replies with `chat_id` and `message_thread_id`. Run once inside each topic and copy to `.env`.
- **Only read GENERAL for orders:** `on_text` ignores other topics and bot messages (including itself).
- **Replies:** `/paid` and `/kok` need `reply_to_message`. A reply to a `forum_topic_created` message = "no reply". Replying to the bot's own UNPAID/KOK post is also valid (looked up through `order_posts`).
- **Deleting messages (v1.1):** a bot can delete **its own** messages in a group it administers, but Telegram may refuse for **old** messages (a ~48-hour limit has applied in some cases) or if the delete permission is missing. That is why §4.6 has an **edit fallback** (`ON_DELETE_FAIL=edit`) that rewrites the old post to a short "moved" notice instead. **Test with an old post in your real group.**
- **`/total` arguments:** `context.args` is a list; use `args[0] if args else None`. `/total@YourBot` works automatically with `CommandHandler`. Reply in the topic where it was typed (use `message_thread_id` of the command message).
- **Command time:** use `update.message.date` (UTC) as `occurred_at` — don't call `datetime.now()` in services.
- **Edited messages:** register an `edited_message` handler → `register_message` (upsert; only `PENDING` records change).
- **Authorization:** optional `ALLOWED_USER_IDS` for `/paid`, `/kok`, `/total`. Empty = anyone in the group. Optional `TOTAL_ALLOWED_USER_IDS` to restrict `/total` more tightly (falls back to `ALLOWED_USER_IDS` when empty).
- **Parse failures:** log only. `REPLY_ON_PARSE_ERROR=false` by default.

---

## 8. Config (`.env.example`)

```ini
BOT_TOKEN=123456:ABC...
CHAT_ID=-1001234567890
THREAD_UNPAID=0000
THREAD_PAID=0000
THREAD_KOK=0000
ALLOWED_USER_IDS=            # comma-separated, empty = everyone
TOTAL_ALLOWED_USER_IDS=      # optional, empty = same as ALLOWED_USER_IDS
DB_PATH=./data/orders.db
TIMEZONE=Asia/Phnom_Penh
DATE_FORMAT=%d/%m/%Y

# v1.1 feature flags
DELETE_UNPAID_ON_MOVE=true   # delete UNPAID post after /paid or /kok
DELETE_KOK_ON_PAID=true      # delete KOK post(s) after /paid
SETTLE_KOK_BY_NAME=true      # /paid also closes OTHER open KOK orders with the same name
ON_DELETE_FAIL=edit          # edit | ignore

REPLY_ON_PARSE_ERROR=false
LOG_LEVEL=INFO
```
`config.py` exposes a frozen `Settings`. `main.py` builds `OrderPolicy(delete_unpaid_on_move, delete_kok_on_paid, settle_kok_by_name, on_delete_fail)` from it and injects that into `OrderService`.

---

## 9. Message templates (`formatting/messages.py`)

All **pure**: `(data, formatting info) -> str`. Escape user text if using HTML parse mode.

```
unpaid_post(order)   →  🕐 មិនទាន់ pay
                        👤 Name / 📦 Qty / 💵 Total $ / 💴 Total ៛ / 📝 Remark (if any) / 📅 Date

paid_post(order)     →  ✅ Paid
                        Name / Qty / Total USD / Total Riel / Date

kok_post(order)      →  📦 ទុកអីវ៉ាន់
                        Name / Qty / Prepaid $ (ONLY if prepaid exists) / Total $ / Date

moved_notice(order, topic)  → short text used when a delete fails and we edit instead,
                              e.g. "↪️ {name} — moved to PAID" (v1.1)

total_report(summary, day)  →  💰 Money received — 27/10/2026
                               ✅ Paid: {paid_count} → ${paid_usd}
                               📦 Kok prepaid: {kok_count} → ${kok_usd}
                               ━━━━━━━━━━
                               Total: ${total_usd}
                            (if both counts are 0: "No payment recorded on 27/10/2026")

error_*()            →  no_reply, not_found, already_paid, bad_amount, prepaid_too_big,
                        bad_date, not_authorized
```
Formatting helpers: USD → `$26.00`, riel → `106,000៛`, date → `DATE_FORMAT` in `TIMEZONE`.

---

## 10. Service contracts

```python
@dataclass(frozen=True)
class OrderPolicy:
    delete_unpaid_on_move: bool
    delete_kok_on_paid: bool
    settle_kok_by_name: bool
    on_delete_fail: str   # "edit" | "ignore"

class OrderService:
    def __init__(self, repo, publisher, fmt, policy: OrderPolicy, log): ...
    def register_message(self, msg: IncomingMessage) -> list[Order]: ...
    def mark_paid(self, ref: MessageRef, actor: Actor, occurred_at: datetime) -> list[Order]: ...
    def mark_kok(self, ref: MessageRef, prepaid_raw: str | None,
                 actor: Actor, occurred_at: datetime) -> list[Order]: ...

class ReportService:
    def __init__(self, repo, tz: ZoneInfo): ...
    def daily_total(self, day: date) -> CashSummary: ...
```
- **Idempotent register:** re-registering the same message never creates a second UNPAID post.
- **Multi-record messages:** each record independent; one failure must not block others. Track `consumed_ids` so two records with the same name can't settle the same KOK order twice.
- **Order of operations:** DB commit → post new message → delete old ones (§2 rules 14–15).
- **Name-settle safety:** log an INFO line for every KOK order closed by name (`order ids`, `name_key`) and a WARNING if `ledger.plan_paid` had to clamp cash to 0.
- `remove_post` (§4.6) never raises.

---

## 11. Build order for Copilot (one step, run tests, then next)

| Step | Build | Done when |
|---|---|---|
| 1 | `domain/models.py`, `errors.py`, `money.py`, `names.py`, `rules.py` + tests | money/names/rules tests green |
| 2 | `domain/parser.py` + `test_parser.py` | all §12.1 cases pass |
| 3 | `domain/dates.py`, `domain/ledger.py` + tests | all §12.2–12.3 cases pass, incl. invariant & timezone boundary |
| 4 | `config.py`, `.env.example` | missing var → clear error |
| 5 | `storage/` migration + `sqlite_repo.py` + tests (`:memory:` DB) | upsert idempotent; `apply` atomic (rollback test); `find_by_message` matches source id and live post id; `find_open_kok_by_name`; `sum_cash` ranges |
| 6 | `ports.py`, `formatting/messages.py` + tests | snapshot tests of all templates |
| 7 | `services/order_service.py`, `report_service.py` + tests with **fake** repo & publisher | flows 4.1–4.6 pass without Telegram, incl. delete failures |
| 8 | `telegram_layer/` + `main.py` | bot runs; `/topicid` works |
| 9 | End-to-end manual test in a test group | checklist §13 |
| 10 | (Phase 2) retry job for failed deletes, `/total` detail list, CSV export | touches new files + one line in `main.py` |

---

## 12. Required test cases

### 12.1 Parser
| Input | Expected |
|---|---|
| `Rin channvontey:26$=6=106000 no deli` | `Rin channvontey`, 26, 6, 106000, remark `no deli` |
| `jenzxy Roth=9.5$=2=38000` | ok, remark None |
| `Borann Ouch =18.5$=5=75500` | name trimmed |
| `Srey neang =12$=3=49000` | ok |
| `Sopha dy =5.5$=1=225000` | ok |
| `❤️❤️\nSopha dy =5.5$=1=225000` | 1 result, `line_index=1` |
| 4 example lines in one message | 4 results, indexes 0–3 |
| `A=$5=1=20,000` | riel 20000 |
| `hello everyone` | `[]` |
| `A=5$=0=1000` | `[]` |
| `=5$=1=1000` | `[]` |
| `A=5$=1` | `[]` |

`parse_usd`: `"5"`, `"5$"`, `"$5"`, `"5.5$"`, `" $ 5.50 "` valid; `""`, `"abc"`, `"-3"`, `"5$$"` → `InvalidAmount`.
`normalize_name`: `"Srey  Neang "` == `"srey neang"`.

### 12.2 Dates (`today = 2026-10-27`)
| Arg | Result |
|---|---|
| `None`, `""`, `"today"` | 2026-10-27 |
| `"ytd"`, `"YTD"`, `"yesterday"` | 2026-10-26 |
| `"25-10-26"` | 2026-10-25 |
| `"25-10-2026"`, `"25/10/26"`, `"25.10.26"` | 2026-10-25 |
| `"32-10-26"`, `"abc"`, `"1-13-26"` | `InvalidDate` |

Timezone boundary: event at `2026-10-27T18:30:00Z` (= 28/10 01:30 in Phnom Penh) is inside `day_bounds_utc(2026-10-28)` and outside `2026-10-27`.

### 12.3 Ledger (cash)
| Scenario | Expected cash events |
|---|---|
| PENDING $26 → `/paid` | PAID +26 |
| PENDING $26 → `/kok 5$` | KOK +5 |
| …then `/paid` (same record) | PAID +21 → Σ = 26 |
| PENDING → `/kok` (no amount) | KOK +0 (not counted in `/total`) |
| KOK prepaid 5 → `/kok 8$` | KOK +3 |
| KOK prepaid 5 → `/kok` (no amount) | KOK +0, prepaid stays 5 |
| `/kok 50$` on $26 order | `PrepaidExceedsTotal`, nothing written |
| X: KOK prepaid $5, new Y same name $30 → `/paid` Y | Y PAID +25, X SETTLED +0 (X→PAID); Σ = 30 |
| Y total < prepaid of X | Y cash clamped to 0 + warning |
| `/paid` twice | second → `AlreadyPaid`, no new event |

### 12.4 Service (fakes)
- `/paid` on PENDING: PAID post created, UNPAID post deleted, row cleared from `order_posts`, **order row still in DB**.
- Delete fails + `on_delete_fail=edit`: post edited to moved notice, status still correct.
- Publishing the new post fails: UNPAID post is **not** deleted.
- `/kok` twice: old KOK post deleted, new one stored.
- Flags off: `DELETE_UNPAID_ON_MOVE=false` keeps UNPAID post; `SETTLE_KOK_BY_NAME=false` leaves other same-name KOK orders untouched.
- Two same-name records in one message, one open KOK order: only one is settled against it.

---

## 13. Manual acceptance checklist

- [ ] Post the 4 example lines in General → 4 messages appear in UNPAID.
- [ ] Post `❤️❤️` + one order line → 1 UNPAID post.
- [ ] Reply `/paid` → PAID topic gets Name, Qty, USD, Riel, Date; **UNPAID post disappears**; DB row still exists with status PAID.
- [ ] Reply `/paid` again → "already paid", nothing posted, `/total` unchanged.
- [ ] Reply `/kok` → KOK post **without** prepaid; UNPAID post disappears.
- [ ] Reply `/kok 5$` → KOK post **with** prepaid $5.00.
- [ ] `/kok 999$` on a $10 order → rejected, nothing posted/deleted.
- [ ] `/kok abc` → "invalid amount".
- [ ] Reply `/paid` to that KOK order → PAID post created, **KOK post disappears**.
- [ ] Create KOK order for "Dara" ($5 prepaid); post a NEW line for "dara" and reply `/paid` → new PAID post, the old KOK post disappears, `/total` for today counts the new order as total − $5.
- [ ] `/paid` without replying → helpful error.
- [ ] Reply `/paid` to a multi-line message → one PAID post per record.
- [ ] Edit an order message before payment → DB and UNPAID post updated, no duplicate.
- [ ] `/total`, `/total ytd`, `/total 27-10-26`, `/total 27-10-2026` all work; `/total abc` → bad-date message.
- [ ] A `/kok 5$` + `/paid` (balance) on the same order gives a `/total` of the **full price** across the two days, not full + 5.
- [ ] Try `/paid` on an UNPAID post that is several days old → deletion works, or falls back to the "moved" edit.
- [ ] Messages in other topics are ignored; bot ignores its own messages.
- [ ] Restart the bot → data still there, no duplicate posts.

---

## 14. Change-impact matrix (what to touch for each change)

| I want to… | Touch only |
|---|---|
| Change message wording / emoji / language | `formatting/messages.py` |
| Change `/total` report layout | `formatting/messages.py` (`total_report`) |
| Change input format (new separator, extra field) | `domain/parser.py`, `models.py`, new migration, `sqlite_repo.py`, `messages.py` |
| Change how cash is counted (e.g. kok counts differently) | `domain/ledger.py` + `test_ledger.py` only |
| Count `/total` by order date instead of command date | `sqlite_repo.sum_cash` (+ one test); ledger and handlers untouched |
| Add a new `/total` argument (e.g. `week`) | `domain/dates.py` (+ `report_service` if it becomes a range) |
| Turn off message deletion / name-settle | `.env` flags only |
| Match names differently (e.g. ignore diacritics) | `domain/names.py` + migration to re-key `name_key` |
| Add a new command (e.g. `/cancel`) | `rules.py`, `ledger.py`, `order_service.py`, `handlers.py`, `messages.py` |
| Add a new topic | `Topic` enum, `config.py`, `publisher.py` mapping, `.env` |
| Rename / move a topic | `.env` only |
| Switch DB (SQLite → Postgres) | new `storage/postgres_repo.py` + `main.py` |
| Switch bot library (PTB → aiogram) | `telegram_layer/` + `main.py` |
| Change timezone / date format | `.env` |
| Restrict who can use commands / `/total` | `.env` |

If a change forces you to edit a file **not** listed on its row, a Golden Rule was violated — fix the design first.

---

## 15. Coding rules

- Python 3.11+, full type hints.
- `dataclass(frozen=True)` for value objects; `Enum` for fixed sets; no magic strings.
- Logging via `logging` (no `print`). Log: order created, status changed, cash event recorded, post deleted/edited/failed, name-settle, parse skipped.
- No global mutable state. Build everything in `main.py`; pass via constructors.
- No `datetime.now()` inside `domain/` or `services/` — pass time in.
- Catch **domain** exceptions in handlers → `messages.error_*`; a global error handler logs unexpected ones and keeps the bot alive.
- Format with `ruff` + `black`; test with `pytest`; keep functions under ~30 lines.
- Every bug fix starts with a failing test.
- `requirements.txt`: `python-telegram-bot>=21`, `python-dotenv`, `pytest`, `ruff`, `black`. (`zoneinfo` is stdlib; on minimal Linux images install `tzdata`.)

---

## 16. Deployment notes

- Run as a `systemd` service (or Docker) on a small VPS (e.g. DigitalOcean droplet). Polling needs no public IP.
- Keep `.env` out of git. Back up `data/orders.db` daily (`sqlite3 .backup`) — it now also holds your money ledger.
- One bot instance per token (two pollers → `Conflict` errors).

---

## 17. Open decisions (defaults chosen — change in `.env` / `ledger.py` if wrong)

1. `/paid` on a multi-record message applies to **all** its records.
2. `kok → paid` is allowed; `paid → *` is blocked.
3. Prepaid greater than the total is rejected.
4. Post dates use the **order message date**; `/total` uses the **command date**.
5. **Cash for a KOK→PAID order = total − prepaid** (prepaid was already counted when `/kok` was used), so nothing is double counted.
6. **Same-name settlement:** exact match after `normalize_name`; every open KOK order with that name is closed; cash for the new paid order = its total − their prepaid (clamped at 0). Turn off with `SETTLE_KOK_BY_NAME=false` if names are often shared by different customers.
7. `/total` is **USD only**; riel amounts are not summed (they are the same price in another currency).
8. `ytd` = yesterday (by product request).
9. If Telegram refuses to delete a post, the bot edits it to a "moved" notice and keeps going.
