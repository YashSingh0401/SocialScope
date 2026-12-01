CREATE TABLE IF NOT EXISTS investigations (
    investigation_id TEXT PRIMARY KEY,
    alert_id TEXT NOT NULL,
    topic TEXT NOT NULL,
    verdict TEXT NOT NULL DEFAULT 'INVESTIGATING',
    analyst TEXT NOT NULL DEFAULT 'Lead Analyst',
    notes TEXT NOT NULL DEFAULT '',
    revision INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS investigations_alert_id_idx ON investigations(alert_id);
CREATE INDEX IF NOT EXISTS investigations_updated_at_idx ON investigations(updated_at);

CREATE TABLE IF NOT EXISTS investigation_decisions (
    decision_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    investigation_id TEXT NOT NULL REFERENCES investigations(investigation_id),
    decision TEXT NOT NULL,
    note TEXT NOT NULL,
    analyst TEXT NOT NULL,
    revision INTEGER NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
