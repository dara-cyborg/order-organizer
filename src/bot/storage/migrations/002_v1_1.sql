ALTER TABLE orders ADD COLUMN name_key TEXT NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS order_posts (
  order_id   INTEGER NOT NULL REFERENCES orders(id),
  chat_id    INTEGER NOT NULL,
  topic      TEXT NOT NULL,
  message_id INTEGER NOT NULL,
  PRIMARY KEY (order_id, topic),
  UNIQUE (chat_id, topic, message_id)
);

INSERT OR IGNORE INTO order_posts (order_id, topic, message_id)
SELECT id, 'UNPAID', unpaid_post_id
FROM orders
WHERE unpaid_post_id IS NOT NULL;

ALTER TABLE order_events ADD COLUMN cash_delta_usd_cents INTEGER NOT NULL DEFAULT 0;
ALTER TABLE order_events ADD COLUMN related_order_id INTEGER REFERENCES orders(id);

CREATE INDEX IF NOT EXISTS idx_order_posts_message
  ON order_posts(topic, message_id);
