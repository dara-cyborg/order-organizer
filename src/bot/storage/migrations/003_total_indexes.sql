CREATE INDEX IF NOT EXISTS idx_events_time
  ON order_events(event, created_at);
