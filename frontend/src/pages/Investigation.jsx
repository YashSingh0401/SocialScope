import React, { useState, useEffect } from 'react';
import ScreenCard from '../components/ScreenCard';
import { api } from '../services/api';
import { useFilters } from '../context/FilterContext';

export default function Investigation({
  alertId,
  workspaceId,
  alertsData,
  evidence,
  onNavigate,
}) {
  const { datasetVersion } = useFilters();
  const activeAlert =
    (alertsData?.alerts || []).find((a) => a.alert_id === alertId) ||
    (alertsData?.alerts || [])[0] ||
    null;

  const targetId = alertId || activeAlert?.alert_id || 'inv_default';

  const [invRecord, setInvRecord] = useState(null);
  const [notFound, setNotFound] = useState(false);
  const [decision, setDecision] = useState('CONFIRMED');
  const [notes, setNotes] = useState('');
  const [statusMsg, setStatusMsg] = useState('');
  const [conflictMsg, setConflictMsg] = useState('');
  const [saving, setSaving] = useState(false);

  const loadInvestigation = async () => {
    setNotFound(false);
    setConflictMsg('');
    try {
      const data = await api.v1GetInvestigation(workspaceId, targetId);
      setInvRecord(data);
      setDecision(data.verdict || 'CONFIRMED');
      setNotes(data.notes || '');
    } catch (err) {
      if (err.status === 404) {
        setInvRecord(null);
        setNotFound(true);
      }
    }
  };

  useEffect(() => {
    if (workspaceId && targetId) loadInvestigation();
  }, [workspaceId, targetId]);

  const handleInitializeAndSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setStatusMsg('');
    setConflictMsg('');
    try {
      if (notFound || !invRecord) {
        const created = await api.v1CreateInvestigation(workspaceId, {
          id: targetId,
          alert_id: activeAlert?.alert_id || targetId,
          topic: activeAlert?.topic_label || activeAlert?.topic || targetId,
          verdict: decision,
          notes,
        });
        setInvRecord(created.entry);
        setNotFound(false);
        setStatusMsg(`Created investigation (revision ${created.entry.revision}).`);
      } else {
        const res = await api.v1RecordDecision(workspaceId, invRecord.investigation_id, {
          decision,
          note: notes,
          expected_revision: invRecord.revision,
        });
        setStatusMsg(`Decision saved (revision ${res.entry.revision}).`);
        await loadInvestigation();
      }
    } catch (err) {
      if (err.status === 409) {
        setConflictMsg(err.message || 'Stale edit conflict (409): record was updated by another analyst.');
      } else {
        setConflictMsg(err.message || 'Failed to save decision.');
      }
    } finally {
      setSaving(false);
    }
  };

  const samples = activeAlert?.evidence_samples || (evidence?.items || []).slice(0, 6);
  const evidenceRows = samples.map((ev) => ({
    cells: [
      <code key="1">{ev.actor || ev.actor_ref || 'missing_actor'}</code>,
      <span key="2" className={`platform-pill ${ev.platform}`}>{ev.platform}</span>,
      <span key="3">{ev.text?.slice(0, 140)}</span>,
    ],
  }));

  const primaryContent = (
    <div>
      {activeAlert ? (
        <div className="inspector-box" style={{ marginBottom: '16px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
            <strong style={{ fontSize: '14px', color: 'var(--color-navy-heading)' }}>
              {activeAlert.topic_label || activeAlert.topic}
            </strong>
            <span className={`attention-badge ${(activeAlert.threat_level || activeAlert.severity || 'low').toLowerCase()} tabular-nums`}>
              Score: {activeAlert.attention_score}/100
            </span>
          </div>
          <div style={{ fontSize: '12.5px', color: 'var(--color-text-muted)', marginBottom: '10px' }}>
            {(activeAlert.reasons || []).join(' · ')}
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))', gap: '8px' }}>
            {Object.entries(activeAlert.signals || {}).map(([k, v]) => (
              <div key={k} style={{ padding: '8px', background: 'var(--color-bg-subtle)', border: '1px solid var(--color-border)', borderRadius: '4px' }}>
                <div style={{ fontSize: '11px', color: 'var(--color-text-muted)', textTransform: 'uppercase' }}>{k.replace(/_/g, ' ')}</div>
                <div className="tabular-nums" style={{ fontSize: '15px', fontWeight: 700, color: 'var(--color-navy-heading)' }}>
                  {(Number(v) * 100).toFixed(0)}%
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="inspector-box" style={{ marginBottom: '16px' }}>
          <strong>Case ID:</strong> <code>{targetId}</code>
          {notFound && <div style={{ fontSize: '12px', color: 'var(--color-text-muted)', marginTop: '4px' }}>No persisted investigation exists for this ID yet (HTTP 404). Submit a decision below to create it.</div>}
        </div>
      )}

      <h4 className="section-headline" style={{ marginBottom: '8px' }}>Audit trail</h4>
      {invRecord?.audit_history?.length > 0 ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
          {invRecord.audit_history.map((a, i) => (
            <div key={i} className="inspector-box">
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                <strong>{a.decision} (rev {a.revision})</strong>
                <span className="tabular-nums" style={{ color: 'var(--color-text-muted)' }}>{a.timestamp}</span>
              </div>
              <div style={{ fontSize: '12px', color: 'var(--color-text-main)', marginTop: '4px' }}>
                {a.analyst}: {a.note}
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div style={{ fontSize: '12.5px', color: 'var(--color-text-muted)' }}>
          No recorded decisions yet.
        </div>
      )}
    </div>
  );

  const inspectorContent = (
    <form onSubmit={handleInitializeAndSave} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h4 className="section-headline">Analyst decision</h4>
        {invRecord && <span className="role-tag tabular-nums">Rev {invRecord.revision}</span>}
      </div>

      {statusMsg && (
        <div style={{ padding: '8px 10px', background: '#f0fdf4', border: '1px solid #bbf7d0', borderRadius: '4px', fontSize: '12px', color: '#166534' }}>
          {statusMsg}
        </div>
      )}
      {conflictMsg && (
        <div className="state-banner error" style={{ borderRadius: '4px', fontSize: '12px' }} role="alert">
          {conflictMsg}
          <div style={{ marginTop: '6px' }}>
            <button type="button" className="btn-secondary btn-small" onClick={loadInvestigation}>
              Reload latest revision
            </button>
          </div>
        </div>
      )}

      <div className="auth-form-field" style={{ marginBottom: '4px' }}>
        <label htmlFor="inv-verdict">Verdict</label>
        <select
          id="inv-verdict"
          className="scope-select"
          value={decision}
          onChange={(e) => setDecision(e.target.value)}
        >
          <option value="CONFIRMED">Confirmed (Escalate)</option>
          <option value="INVESTIGATING">Investigating</option>
          <option value="DISMISSED">Dismissed (False Positive)</option>
        </select>
      </div>

      <div className="auth-form-field" style={{ marginBottom: '4px' }}>
        <label htmlFor="inv-notes">Review notes</label>
        <textarea
          id="inv-notes"
          className="scope-input"
          rows={5}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder="Document rationale and evidence references..."
        />
      </div>

      <button type="submit" className="btn-primary" disabled={saving}>
        {saving ? 'Saving...' : invRecord ? 'Record Decision' : 'Create & Record Decision'}
      </button>

      <button type="button" className="btn-secondary btn-small" onClick={() => onNavigate('/reports')}>
        Export Versioned Report
      </button>
    </form>
  );

  return (
    <div className="screen-container">
      <div className="screen-header">
        <div className="screen-route-meta">
          <span className="route-pill">/investigations/{targetId}</span>
          <span className="section-kicker">Case Review</span>
        </div>
        <h1 className="screen-title">Investigation Workbench</h1>
        <p className="screen-subtitle">
          Optimistically locked analyst decisions with explicit revision tracking and audit trail.
        </p>
      </div>

      <ScreenCard
        scopeFilters={[`Workspace: ${workspaceId}`, `Case: ${targetId}`, `Version: ${datasetVersion}`]}
        metricCards={[
          { label: 'Revision', value: invRecord?.revision ?? 0, sub: notFound ? 'Unsaved' : 'Persisted' },
          { label: 'Verdict', value: invRecord?.verdict || 'UNREVIEWED', sub: invRecord?.analyst || '—' },
          { label: 'Sampled evidence', value: samples.length, sub: 'records attached' },
        ]}
        primaryContent={primaryContent}
        inspectorContent={inspectorContent}
        evidenceColumns={['Actor', 'Platform', 'Excerpt']}
        evidenceRows={evidenceRows}
        evidenceTitle="Evidence window"
      />
    </div>
  );
}
