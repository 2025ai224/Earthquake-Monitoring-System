-- Raw batches: one row for every file saved by the ingestion step
CREATE TABLE IF NOT EXISTS batches (
    batch_id     TEXT PRIMARY KEY,
    source       TEXT NOT NULL CHECK (source IN ('usgs', 'emsc', 'csv')),
    raw_path     TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending'
                 CHECK (status IN ('pending', 'processing', 'done', 'failed')),
    record_count INTEGER,
    attempts     INTEGER NOT NULL DEFAULT 0,
    error        TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Which worker took the batch, and when (added later, so an old database gets them too)
ALTER TABLE batches ADD COLUMN IF NOT EXISTS worker TEXT;
ALTER TABLE batches ADD COLUMN IF NOT EXISTS started_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_batches_status ON batches (status);


-- Clean earthquakes: the permanent store (Redis is only for live messages)
CREATE TABLE IF NOT EXISTS earthquakes (
    id                 BIGSERIAL PRIMARY KEY,
    source             TEXT NOT NULL CHECK (source IN ('usgs', 'emsc', 'csv')),
    source_event_id    TEXT NOT NULL,
    event_time         TIMESTAMPTZ NOT NULL,
    latitude           DOUBLE PRECISION NOT NULL,
    longitude          DOUBLE PRECISION NOT NULL,
    depth_km           DOUBLE PRECISION NOT NULL,
    magnitude          DOUBLE PRECISION NOT NULL,
    magnitude_type     TEXT,
    magnitude_category TEXT,
    place              TEXT,
    batch_id           TEXT REFERENCES batches (batch_id),
    duplicate_of       BIGINT REFERENCES earthquakes (id),
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- The same earthquake from the same source can exist only once.
    -- This is what makes the upsert safe to repeat (idempotency).
    UNIQUE (source, source_event_id)
);

CREATE INDEX IF NOT EXISTS idx_earthquakes_event_time ON earthquakes (event_time DESC);
CREATE INDEX IF NOT EXISTS idx_earthquakes_magnitude ON earthquakes (magnitude);
