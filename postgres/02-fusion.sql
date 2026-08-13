\c fusion

CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    entity TEXT,
    event_type TEXT,
    location TEXT,
    timestamp TIMESTAMPTZ,
    description TEXT NOT NULL DEFAULT '',
    extras JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL CHECK (status IN ('quarantined', 'pending_review', 'promoted')),
    quarantine_reason TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS event_sources (
    event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    source_name TEXT NOT NULL,
    source_record_id TEXT NOT NULL,
    PRIMARY KEY (event_id, source_name, source_record_id)
);

CREATE TABLE IF NOT EXISTS audit_log (
    id BIGSERIAL PRIMARY KEY,
    at TIMESTAMPTZ NOT NULL DEFAULT now(),
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    event_id TEXT,
    details JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS ingest_audit (
    id BIGSERIAL PRIMARY KEY,
    at TIMESTAMPTZ NOT NULL DEFAULT now(),
    source_name TEXT,
    url TEXT,
    status TEXT,
    latency_ms INTEGER,
    retry_count INTEGER,
    details JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS events_status_idx ON events (status);
CREATE INDEX IF NOT EXISTS events_entity_idx ON events (entity);
CREATE INDEX IF NOT EXISTS audit_log_event_idx ON audit_log (event_id);

GRANT ALL ON ALL TABLES IN SCHEMA public TO fusion;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO fusion;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO fusion;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO fusion;
