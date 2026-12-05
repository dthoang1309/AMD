-- Processing worker baseline: completion receipts make redelivered work
-- idempotent; the outbox pairs receipts with their result events.
CREATE TABLE IF NOT EXISTS outbox (
    id uuid PRIMARY KEY,
    queue text NOT NULL,
    payload jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    published_at timestamptz
);
CREATE TABLE IF NOT EXISTS receipts (
    job_id uuid PRIMARY KEY,
    output jsonb NOT NULL,
    completed_at timestamptz NOT NULL DEFAULT now()
);
