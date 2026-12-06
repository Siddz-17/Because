-- Postgres. Ledger writes need multi-row transactions.
CREATE TABLE orders (
  id            TEXT PRIMARY KEY,
  amount_minor  BIGINT NOT NULL,          -- integer cents, never float
  currency      CHAR(3) NOT NULL,
  status        TEXT NOT NULL
);

CREATE TABLE idempotency_keys (
  key         TEXT PRIMARY KEY,
  response    JSONB,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()  -- swept after 24h
);
