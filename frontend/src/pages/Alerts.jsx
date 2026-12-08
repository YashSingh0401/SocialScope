import React, { useState } from 'react';
import ScreenCard from '../components/ScreenCard';
import { useFilters } from '../context/FilterContext';

export default function Alerts({ alertsData, isLoading = false, errorNotice = '', onSelectAlert, onNavigate }) {
  const { datasetVersion } = useFilters();
  const [severityFilter, setSeverityFilter] = useState('all');
  const [selectedId, setSelectedId] = useState(null);

  const alerts = alertsData?.alerts || [];
  const filtered = alerts.filter((a) => {
    if (severityFilter === 'all') return true;
    const sev = (a.threat_level || a.severity || '').toLowerCase();
    return sev === severityFilter.toLowerCase();
  });

  const activeAlert =
    filtered.find((a) => a.alert_id === selectedId) || filtered[0] || null;

  const criticalCount = alerts.filter((a) => ['CRITICAL', 'HIGH'].includes((a.threat_level || a.severity || '').toUpperCase())).length;

  const evidenceRows = filtered.map((alt) => {
    const sev = alt.threat_level || alt.severity || 'LOW';
    return {
      cells: [
        <strong key="1" style={{ color: 'var(--color-navy-heading)' }}>{alt.topic_label || alt.topic}</strong>,
        <span key="2" className={`attention-badge ${sev.toLowerCase()} tabular-nums`}>
          {alt.attention_score}/100 ({sev})
        </span>,
        <span key="3" className="tabular-nums">
          {alt.analyzed_volume ?? alt.evidence_samples?.length ?? 0} events · {(alt.reasons && alt.reasons[0]) || 'Click to investigate'}
        </span>,
      ],
      alert_id: alt.alert_id,
    };
  });

  const primaryContent = (
    <div>
      <div className="section-headline-row">
        <div>
          <h4 className="section-headline">Prioritized attention queue</h4>
          <span style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
            Ranked by multi-signal attention score. Timing & text similarity are flagged for human review.
          </span>
        </div>
        <select
          className="scope-select"
          value={severityFilter}
          onChange={(e) => setSeverityFilter(e.target.value)}
          aria-label="Filter alerts by severity"
        >
          <option value="all">All severities ({alerts.length})</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
      </div>

      {filtered.length === 0 ? (
        <div className="empty-data-state" style={{ padding: '24px' }}>
          <div className="empty-data-title">No alerts in this scope</div>
          <p className="empty-data-desc">No alert clusters matched the active filter or dataset version.</p>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
          {filtered.map((alt) => {
            const sev = alt.threat_level || alt.severity || 'LOW';
            const isActive = activeAlert?.alert_id === alt.alert_id;
            return (
              <div
                key={alt.alert_id}
                className="alert-inspector-card"
                style={{
                  borderColor: isActive ? 'var(--color-teal)' : 'var(--color-border)',
                  background: isActive ? 'var(--color-bg-subtle)' : '#ffffff',
                }}
                onClick={() => setSelectedId(alt.alert_id)}
              >
                <div className="alert-inspector-top">
                  <strong style={{ fontSize: '13.5px', color: 'var(--color-navy-heading)' }}>
                    {alt.topic_label || alt.topic}
                  </strong>
                  <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                    <span className={`attention-badge ${sev.toLowerCase()} tabular-nums`}>
                      {alt.attention_score}/100 ({sev})
                    </span>
                    <button
                      type="button"
                      className="btn-primary btn-small"
                      onClick={(e) => {
                        e.stopPropagation();
                        onSelectAlert(alt.alert_id);
                      }}
                    >
                      Open Investigation
                    </button>
                  </div>
                </div>
                <div style={{ fontSize: '12px', color: 'var(--color-text-muted)', marginTop: '6px' }}>
                  {(alt.reasons || []).slice(0, 2).join(' · ')}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );

  const inspectorContent = (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
      <h4 className="section-headline">Signal contributions</h4>
      {activeAlert ? (
        <>
          <div className="inspector-box">
            <strong style={{ fontSize: '13px', color: 'var(--color-navy-heading)' }}>
              {activeAlert.topic_label || activeAlert.topic}
            </strong>
            <div style={{ marginTop: '8px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
              {Object.entries(activeAlert.signals || {}).map(([sig, val]) => (
                <div key={sig} style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                  <span>{sig.replace(/_/g, ' ')}</span>
                  <strong className="tabular-nums">{(Number(val) * 100).toFixed(0)}%</strong>
                </div>
              ))}
            </div>
          </div>
          {activeAlert.patient_zero && (
            <div className="inspector-box">
              <div style={{ fontSize: '11.5px', fontWeight: 700, color: 'var(--color-text-muted)', textTransform: 'uppercase' }}>
                Earliest Recorded Event
              </div>
              <div style={{ fontSize: '12px', marginTop: '4px' }}>
                <code>{activeAlert.patient_zero.actor_ref}</code> ({activeAlert.patient_zero.platform})
              </div>
              <div className="tabular-nums" style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>
                {activeAlert.patient_zero.timestamp}
              </div>
            </div>
          )}
          <button type="button" className="btn-primary" onClick={() => onSelectAlert(activeAlert.alert_id)}>
            Review & Adjudicate
          </button>
        </>
      ) : (
        <div className="inspector-box" style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
          Select an alert to inspect signal weights.
        </div>
      )}
    </div>
  );

  return (
    <div className="screen-container">
      <div className="screen-header">
        <div className="screen-route-meta">
          <span className="route-pill">/alerts</span>
          <span className="section-kicker">Attention Queue</span>
        </div>
        <h1 className="screen-title">Prioritized Alerts</h1>
        <p className="screen-subtitle">
          Ranked topic windows combining growth, negative sentiment, network spread, cross-platform coverage, and timing/text similarity.
        </p>
      </div>

      <ScreenCard
        scopeFilters={[`Version: ${datasetVersion}`, `Alerts: ${alerts.length}`]}
        coverageLabel={`${criticalCount} high/critical of ${alerts.length}`}
        errorNotice={errorNotice}
        isLoading={isLoading}
        metricCards={[
          { label: 'Total alerts', value: alerts.length, sub: alertsData?.served_from || 'snapshot' },
          { label: 'High / Critical', value: criticalCount, sub: `${alerts.length > 0 ? ((criticalCount / alerts.length) * 100).toFixed(0) : 0}% of queue` },
          { label: 'CIB flagged', value: alerts.filter((a) => a.cib_evidence?.is_coordinated).length, sub: 'requires human review' },
        ]}
        primaryContent={primaryContent}
        inspectorContent={inspectorContent}
        evidenceColumns={['Topic Cluster', 'Attention Score', 'Primary Rationale']}
        evidenceRows={evidenceRows}
        evidenceTitle="Alert queue"
        onRowClick={(row) => onSelectAlert(row.alert_id)}
      />
    </div>
  );
}
