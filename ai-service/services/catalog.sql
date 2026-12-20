CREATE TABLE IF NOT EXISTS catalog_versions (
    revision text PRIMARY KEY,
    product_count integer NOT NULL CHECK (product_count > 0),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS catalog_products (
    revision text NOT NULL REFERENCES catalog_versions,
    supplier_id text NOT NULL,
    position integer NOT NULL,
    product jsonb NOT NULL,
    PRIMARY KEY (revision, supplier_id),
    UNIQUE (revision, position)
);
CREATE TABLE IF NOT EXISTS catalog_heads (
    namespace text PRIMARY KEY,
    staged text REFERENCES catalog_versions,
    active text REFERENCES catalog_versions,
    collection text
);
CREATE TABLE IF NOT EXISTS catalog_jobs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    namespace text NOT NULL REFERENCES catalog_heads,
    revision text NOT NULL REFERENCES catalog_versions,
    state text NOT NULL CHECK (state IN ('pending','done','failed','superseded')),
    attempts integer NOT NULL DEFAULT 0,
    available_at timestamptz NOT NULL DEFAULT now(),
    error_type text,
    created_at timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz
);
CREATE UNIQUE INDEX IF NOT EXISTS one_pending_job ON catalog_jobs(namespace) WHERE state='pending';

-- Legacy revisions remain full snapshots. New deltas carry ordered membership and changed rows.
ALTER TABLE catalog_versions ADD COLUMN IF NOT EXISTS parent_revision text REFERENCES catalog_versions;
ALTER TABLE catalog_versions ADD COLUMN IF NOT EXISTS members text[];
ALTER TABLE catalog_versions ADD COLUMN IF NOT EXISTS depth smallint NOT NULL DEFAULT 0;
ALTER TABLE catalog_jobs ADD COLUMN IF NOT EXISTS report jsonb;
