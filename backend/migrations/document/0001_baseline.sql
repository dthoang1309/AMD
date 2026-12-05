-- Document Service baseline. Idempotent so databases created before
-- versioned migrations adopt it without changes.
CREATE TABLE IF NOT EXISTS outbox (
    id uuid PRIMARY KEY,
    queue text NOT NULL,
    payload jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    published_at timestamptz
);
CREATE TABLE IF NOT EXISTS documents (
    id uuid PRIMARY KEY,
    owner text NOT NULL,
    filename text NOT NULL,
    source_key text NOT NULL,
    byte_size integer NOT NULL,
    page_count integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '24 hours',
    deleted_at timestamptz
);
CREATE INDEX IF NOT EXISTS documents_owner ON documents(owner);
ALTER TABLE documents ADD COLUMN IF NOT EXISTS source_type text NOT NULL DEFAULT 'pdf';
