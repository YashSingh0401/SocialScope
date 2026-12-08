import React, { useState, useEffect } from 'react';
import ScreenCard from '../components/ScreenCard';
import { api } from '../services/api';
import { useFilters } from '../context/FilterContext';

export default function SourcesAndReplay({ workspaceId, datasets = [], onRefresh, onNavigate }) {
  const { setDatasetVersion } = useFilters();
  const [newDatasetName, setNewDatasetName] = useState('');
  const [newDatasetDesc, setNewDatasetDesc] = useState('');
  const [jsonInput, setJsonInput] = useState('');
  const [selectedDsId, setSelectedDsId] = useState(datasets[0]?.dataset_id || '');
  const [activeJob, setActiveJob] = useState(null);
  const [sourcesMeta, setSourcesMeta] = useState(null);
  const [statusMsg, setStatusMsg] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (!selectedDsId && datasets.length > 0) setSelectedDsId(datasets[0].dataset_id);
  }, [datasets, selectedDsId]);

  useEffect(() => {
    api.getSources().then(setSourcesMeta).catch(() => {});
  }, []);

  const handleCreateDataset = async (e) => {
    e.preventDefault();
    if (!newDatasetName.trim()) return;
    setError('');
    setStatusMsg('');
    try {
      const ds = await api.v1CreateDataset(workspaceId, {
        name: newDatasetName.trim(),
        description: newDatasetDesc.trim(),
      });
      setSelectedDsId(ds.dataset_id);
      setNewDatasetName('');
      setNewDatasetDesc('');
      setStatusMsg(`Dataset '${ds.name}' created (${ds.dataset_id}).`);
      if (onRefresh) onRefresh();
    } catch (err) {
      setError(err.message || 'Failed to create dataset');
    }
  };

  const handleSubmitImport = async (e) => {
    e.preventDefault();
    if (!selectedDsId || !jsonInput.trim()) return;
    setError('');
    setStatusMsg('');
    try {
      const parsed = JSON.parse(jsonInput);
      const events = Array.isArray(parsed) ? parsed : parsed.events;
      const key = `ui-${Date.now()}`;
      const job = await api.v1ImportVersion(workspaceId, selectedDsId, { events }, key);
      setActiveJob(job);
      setStatusMsg(`Queued job ${job.job_id} (version ${job.version_id}).`);
    } catch (err) {
      setError(err.message || 'Invalid JSON or import rejected');
    }
  };

  const handlePollJob = async () => {
    if (!activeJob?.job_id) return;
    try {
      const updated = await api.v1GetJob(workspaceId, activeJob.job_id);
      setActiveJob(updated);
      if (updated.status === 'succeeded' && updated.version_id) {
        setDatasetVersion(updated.version_id);
        if (onRefresh) onRefresh();
      }
    } catch (err) {
      setError(err.message);
    }
  };

  const evidenceRows = datasets.map((ds) => ({
    cells: [
      <strong key="1" style={{ color: 'var(--color-navy-heading)' }}>{ds.name}</strong>,
      <code key="2">{ds.active_version_id || 'pending'}</code>,
      <span key="3" className="tabular-nums">
        {ds.version_count} version(s) · Created {ds.created_at?.slice(0, 10)}
      </span>,
    ],
    dataset: ds,
  }));

  const primaryContent = (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
      {error && <div className="state-banner error" style={{ borderRadius: '4px' }}>{error}</div>}
      {statusMsg && <div className="state-banner" style={{ background: '#f0fdf4', color: '#166534', borderRadius: '4px' }}>{statusMsg}</div>}

      <form onSubmit={handleCreateDataset} className="inspector-box">
        <h4 className="section-headline" style={{ marginBottom: '10px' }}>1. Create workspace dataset</h4>
        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          <input
            type="text"
            className="scope-input"
            placeholder="Dataset name (e.g. youtube-pilot)"
            value={newDatasetName}
            onChange={(e) => setNewDatasetName(e.target.value)}
            required
          />
          <input
            type="text"
            className="scope-input"
            style={{ flex: 1 }}
            placeholder="Description (optional)"
            value={newDatasetDesc}
            onChange={(e) => setNewDatasetDesc(e.target.value)}
          />
          <button type="submit" className="btn-primary btn-small">Create Dataset</button>
        </div>
      </form>

      <form onSubmit={handleSubmitImport} className="inspector-box">
        <h4 className="section-headline" style={{ marginBottom: '10px' }}>2. Import versioned JSON batch (202 async job)</h4>
        <div className="auth-form-field">
          <label htmlFor="target-ds-select">Target dataset</label>
          <select
            id="target-ds-select"
            className="scope-select"
            value={selectedDsId}
            onChange={(e) => setSelectedDsId(e.target.value)}
          >
            <option value="">Select dataset...</option>
            {datasets.map((ds) => (
              <option key={ds.dataset_id} value={ds.dataset_id}>{ds.name}</option>
            ))}
          </select>
        </div>
        <div className="auth-form-field">
          <label htmlFor="json-import-box">CanonicalEvent JSON array</label>
          <textarea
            id="json-import-box"
            className="scope-input"
            rows={5}
            style={{ fontFamily: 'var(--font-mono)', fontSize: '12px' }}
            value={jsonInput}
            onChange={(e) => setJsonInput(e.target.value)}
            placeholder='[{"platform":"reddit","source_id":"r1","timestamp":"2026-11-28T10:00:00Z","text":"Sample event"}]'
          />
        </div>
        <button type="submit" className="btn-primary btn-small" disabled={!selectedDsId}>
          Queue Version Import
        </button>
      </form>
    </div>
  );

  const inspectorContent = (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
      <h4 className="section-headline">Active job status</h4>
      {activeJob ? (
        <div className="inspector-box" style={{ fontSize: '12px' }}>
          <div><strong>Job:</strong> <code>{activeJob.job_id}</code></div>
          <div><strong>Version:</strong> <code>{activeJob.version_id}</code></div>
          <div><strong>Status:</strong> {activeJob.status} · <strong>Stage:</strong> {activeJob.stage}</div>
          {activeJob.totals && (
            <div className="tabular-nums">
              Processed: {activeJob.totals.processed_events} / {activeJob.totals.total_events}
            </div>
          )}
          <div style={{ marginTop: '8px' }}>
            <button type="button" className="btn-secondary btn-small" onClick={handlePollJob}>
              Check Job Progress
            </button>
          </div>
        </div>
      ) : (
        <div className="inspector-box" style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
          Submit an import batch to track durable worker lease & stage progress.
        </div>
      )}

      <h4 className="section-headline" style={{ marginTop: '8px' }}>Recent worker jobs</h4>
      {(sourcesMeta?.processing_jobs || []).slice(0, 4).map((j) => (
        <div key={j.job_id} className="inspector-box" style={{ fontSize: '12px' }}>
          <div><strong>{j.dataset}</strong> ({j.status})</div>
          <div className="tabular-nums" style={{ color: 'var(--color-text-muted)' }}>
            Stage: {j.current_stage} · {j.events_processed}/{j.total_events}
          </div>
        </div>
      ))}
    </div>
  );

  return (
    <div className="screen-container">
      <div className="screen-header">
        <div className="screen-route-meta">
          <span className="route-pill">/sources</span>
          <span className="section-kicker">Datasets & Workers</span>
        </div>
        <h1 className="screen-title">Sources, Imports & Jobs</h1>
        <p className="screen-subtitle">
          Manage workspace datasets, submit idempotent version imports, and monitor background worker stages.
        </p>
      </div>

      <ScreenCard
        scopeFilters={[`Workspace: ${workspaceId}`, `Datasets: ${datasets.length}`]}
        metricCards={[
          { label: 'Workspace datasets', value: datasets.length, sub: 'versioned containers' },
          { label: 'Worker jobs', value: sourcesMeta?.processing_jobs?.length ?? 0, sub: 'tracked in PostgreSQL' },
        ]}
        primaryContent={primaryContent}
        inspectorContent={inspectorContent}
        evidenceColumns={['Dataset Name', 'Active Version', 'Metadata']}
        evidenceRows={evidenceRows}
        evidenceTitle="Workspace datasets (click to activate)"
        onRowClick={(row) => {
          if (row.dataset?.active_version_id) {
            setDatasetVersion(row.dataset.active_version_id);
            onNavigate('/overview');
          }
        }}
      />
    </div>
  );
}
