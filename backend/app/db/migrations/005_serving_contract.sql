-- Phase 2: Asynchronous Serving Contract, Dataset Versioning & Durable Job Queue

CREATE TABLE IF NOT EXISTS datasets (
    dataset_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL DEFAULT 'default-workspace',
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    active_version_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (workspace_id, name)
);

CREATE TABLE IF NOT EXISTS dataset_versions (
    version_id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id),
    version_number INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    event_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    published_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS dataset_events (
    version_id TEXT NOT NULL REFERENCES dataset_versions(version_id),
    event_id UUID NOT NULL REFERENCES events(event_id),
    PRIMARY KEY (version_id, event_id)
);

CREATE TABLE IF NOT EXISTS analysis_jobs (
    job_id UUID PRIMARY KEY,
    workspace_id TEXT NOT NULL DEFAULT 'default-workspace',
    dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id),
    version_id TEXT NOT NULL REFERENCES dataset_versions(version_id),
    idempotency_key TEXT,
    payload_digest TEXT,
    status TEXT NOT NULL DEFAULT 'queued',
    stage TEXT NOT NULL DEFAULT 'queued',
    total_events INTEGER NOT NULL DEFAULT 0,
    processed_events INTEGER NOT NULL DEFAULT 0,
    errors JSONB NOT NULL DEFAULT '[]'::jsonb,
    retry_eligible BOOLEAN NOT NULL DEFAULT true,
    lease_owner TEXT,
    lease_expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    UNIQUE (workspace_id, idempotency_key)
);

CREATE INDEX IF NOT EXISTS analysis_jobs_status_lease_idx
    ON analysis_jobs(status, lease_expires_at);

CREATE TABLE IF NOT EXISTS model_runs (
    run_id UUID PRIMARY KEY,
    workspace_id TEXT NOT NULL DEFAULT 'default-workspace',
    dataset_version_id TEXT,
    model_version TEXT NOT NULL,
    algorithm_version TEXT NOT NULL,
    input_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    parameters JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'running',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    published_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS model_runs_published_idx
    ON model_runs(workspace_id, dataset_version_id, status, published_at DESC);

CREATE TABLE IF NOT EXISTS topic_snapshots (
    run_id UUID NOT NULL REFERENCES model_runs(run_id),
    topic_id INTEGER NOT NULL,
    label TEXT NOT NULL,
    keywords JSONB NOT NULL,
    size INTEGER NOT NULL,
    exemplar_text TEXT,
    exemplar_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, topic_id)
);

CREATE TABLE IF NOT EXISTS topic_memberships (
    run_id UUID NOT NULL REFERENCES model_runs(run_id),
    topic_id INTEGER NOT NULL,
    event_id UUID NOT NULL REFERENCES events(event_id),
    PRIMARY KEY (run_id, event_id)
);

CREATE TABLE IF NOT EXISTS trend_snapshots (
    run_id UUID NOT NULL REFERENCES model_runs(run_id),
    day TEXT NOT NULL,
    volume_now INTEGER NOT NULL,
    volume_baseline DOUBLE PRECISION NOT NULL,
    growth_rate DOUBLE PRECISION NOT NULL,
    is_spike BOOLEAN NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, day)
);

CREATE TABLE IF NOT EXISTS graph_snapshots (
    run_id UUID PRIMARY KEY REFERENCES model_runs(run_id),
    elements JSONB NOT NULL,
    metrics JSONB NOT NULL,
    explicit_edges_count INTEGER NOT NULL DEFAULT 0,
    inferred_edges_count INTEGER NOT NULL DEFAULT 0,
    missing_actors_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS alert_snapshots (
    run_id UUID NOT NULL REFERENCES model_runs(run_id),
    alert_id TEXT NOT NULL,
    topic_label TEXT NOT NULL,
    attention_score INTEGER NOT NULL,
    threat_level TEXT NOT NULL,
    signals JSONB NOT NULL,
    cib_findings JSONB NOT NULL,
    patient_zero JSONB,
    top_amplifiers JSONB NOT NULL,
    analyzed_volume INTEGER NOT NULL,
    dossier JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, alert_id)
);
