-- Job Service baseline (shared by the Job API and its event consumer).
-- Idempotent so databases created before versioned migrations adopt it.
CREATE TABLE IF NOT EXISTS outbox (
    id uuid PRIMARY KEY,
    queue text NOT NULL,
    payload jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    published_at timestamptz
);
CREATE TABLE IF NOT EXISTS jobs (
    id uuid PRIMARY KEY,
    owner text NOT NULL,
    request_id uuid NOT NULL,
    document_id uuid NOT NULL,
    filename text NOT NULL,
    source_key text NOT NULL,
    page_count integer NOT NULL,
    settings jsonb NOT NULL,
    status text NOT NULL DEFAULT 'QUEUED',
    result_key text,
    previews jsonb,
    error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    UNIQUE(owner, request_id)
);
CREATE TABLE IF NOT EXISTS received_events (id uuid PRIMARY KEY, received_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS jobs_document ON jobs(document_id);
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS operation text NOT NULL DEFAULT 'add';
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS text_mask_key text;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS layout jsonb;
