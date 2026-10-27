CREATE TABLE IF NOT EXISTS orders (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id          INTEGER NOT NULL,
  message_id       INTEGER NOT NULL,
  line_index       INTEGER NOT NULL,
  name             TEXT    NOT NULL,
  total_usd_cents  INTEGER NOT NULL,
  qty              INTEGER NOT NULL,
  total_riel       INTEGER NOT NULL,
  remark           TEXT,
  status           TEXT    NOT NULL DEFAULT 'PENDING',
  prepaid_usd_cents INTEGER,
  unpaid_post_id   INTEGER,
  author_id        INTEGER NOT NULL,
  author_name      TEXT    NOT NULL,
  created_at       TEXT    NOT NULL,
  updated_at       TEXT    NOT NULL,
  UNIQUE (chat_id, message_id, line_index)
);
CREATE INDEX IF NOT EXISTS idx_orders_unpaid_post ON orders(chat_id, unpaid_post_id);

CREATE TABLE IF NOT EXISTS order_events (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id   INTEGER NOT NULL REFERENCES orders(id),
  event      TEXT    NOT NULL,
  actor_id   INTEGER,
  actor_name TEXT,
  data_json  TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
