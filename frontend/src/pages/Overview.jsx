import React, { useState, useRef } from 'react';
import ScreenCard from '../components/ScreenCard';
import EvidenceDrawer from '../components/EvidenceDrawer';
import { useFilters } from '../context/FilterContext';

export default function Overview({
  overview,
  trends,
  alerts,
  evidence,
  datasets = [],
  isLoading = false,
  errorNotice = '',
  onChooseDataset,
  onNavigate,
  onSelectAlert,
}) {
  const { datasetVersion, dateRange, language, resetFilters } = useFilters();
  const [showChartTable, setShowChartTable] = useState(false);
  const [selectedRecord, setSelectedRecord] = useState(null);
  const triggerRef = useRef(null);

  if (!datasetVersion) {
    return (
      <div className="screen-container">
        <div className="screen-header">
          <div className="screen-route-meta">
            <span className="route-pill">/overview</span>
            <span className="section-kicker">Workspace Overview</span>
          </div>
          <h1 className="screen-title">Select a dataset to begin analysis</h1>
          <p className="screen-subtitle">Choose an active dataset version or switch to the continuous live stream.</p>
        </div>
        <ScreenCard
          scopeFilters={['No dataset selected']}
          emptyState={
            <div className="empty-data-state">
              <div className="empty-data-title">No dataset version active</div>
              <p className="empty-data-desc">
                Select a dataset version below or open Sources & Jobs to import social data.
              </p>
              <div className="empty-actions">
                <button type="button" className="btn-primary" onClick={() => onChooseDataset('live-stream')}>
                  Choose dataset: live-stream
                </button>
                {datasets.map((ds) => (
                  <button
                    key={ds.dataset_id}
                    type="button"
                    className="btn-secondary"
                    onClick={() => onChooseDataset(ds.active_version_id || ds.dataset_id)}
                  >
                    {ds.name}
                  </button>
                ))}
                <button type="button" className="btn-secondary" onClick={() => onNavigate('/sources')}>
                  Open Sources & Jobs
                </button>
              </div>
            </div>
          }
        />
      </div>
    );
  }

  const totalEvents = overview?.eligible_count ?? overview?.total ?? 0;
  const annotatedCount = overview?.annotated_count ?? 0;
  const coveragePct = totalEvents > 0 ? ((annotatedCount / totalEvents) * 100).toFixed(1) : '0.0';
  const openAlerts = alerts?.alerts?.length ?? 0;
  const spikeCount = trends?.spike_alerts?.length ?? 0;

  const timeline = overview?.timeline || [];
  const maxVal = Math.max(...timeline.map((d) => d.count || 0), 1);

  const platforms = overview?.platforms || [];
  const alertItems = alerts?.alerts || [];
  const evidenceItems = evidence?.items || [];

  const isEmptyFilter = !isLoading && overview && totalEvents === 0;

  const evidenceRows = evidenceItems.slice(0, 8).map((ev) => ({
    cells: [
      <span key="1" className="tabular-nums" style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
        {ev.timestamp ? ev.timestamp.slice(0, 19).replace('T', ' ') + ' UTC' : '—'}
      </span>,
      <span key="2" className={`platform-pill ${ev.platform}`}>{ev.platform}</span>,
      <span key="3">
        <code style={{ fontSize: '11.5px', marginRight: '8px' }}>
          {ev.actor_ref || 'actor_missing'}
        </code>
        {ev.text?.slice(0, 110)}{ev.text?.length > 110 ? '...' : ''}
      </span>,
    ],
    record: ev,
  }));

  const primaryContent = (
    <div>
      <div className="section-headline-row">
        <div>
          <h4 className="section-headline">Activity by day (UTC)</h4>
          <span style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
            {timeline.length > 0
              ? `Observed volume across ${timeline.length} UTC day bucket(s); ${annotatedCount} / ${totalEvents} annotated (${coveragePct}%).`
              : 'No daily volume buckets recorded in this window.'}
          </span>
        </div>
        <div className="view-controls">
          <button
            type="button"
            className={`btn-toggle-view ${!showChartTable ? 'active' : ''}`}
            onClick={() => setShowChartTable(false)}
          >
            Chart
          </button>
          <button
            type="button"
            className={`btn-toggle-view ${showChartTable ? 'active' : ''}`}
            onClick={() => setShowChartTable(true)}
          >
            Table view
          </button>
        </div>
      </div>

      {timeline.length === 0 ? (
        <div className="empty-data-state" style={{ padding: '24px' }}>
          <div className="empty-data-title">No activity in selected window</div>
          <p className="empty-data-desc">Ingest events or widen the date/language filters.</p>
        </div>
      ) : !showChartTable ? (
        <div className="chart-container" aria-label="Daily event counts plot">
          <div className="bar-chart-series">
            {timeline.map((point, idx) => {
              const heightPct = Math.round(((point.count || 0) / maxVal) * 100);
              return (
                <div key={idx} className="bar-column" title={`${point.day}: ${point.count} events`}>
                  <span className="bar-value-tooltip tabular-nums">{point.count}</span>
                  <div className="bar-fill" style={{ height: `${Math.max(4, heightPct)}%` }} />
                  <span className="bar-label tabular-nums">{String(point.day).slice(5, 10)}</span>
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        <div className="evidence-table-container" style={{ marginBottom: '20px' }}>
          <table className="evidence-table" aria-label="Daily volume table">
            <thead>
              <tr>
                <th>Date (UTC)</th>
                <th>Events</th>
                <th>Share of window</th>
              </tr>
            </thead>
            <tbody>
              {timeline.map((t, i) => (
                <tr key={i}>
                  <td className="tabular-nums"><code>{String(t.day).slice(0, 10)}</code></td>
                  <td className="tabular-nums"><strong>{t.count}</strong></td>
                  <td className="tabular-nums">
                    {totalEvents > 0 ? `${((t.count / totalEvents) * 100).toFixed(1)}% (${t.count} / ${totalEvents})` : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Platform Breakdown Cards */}
      <div className="section-headline-row" style={{ marginTop: '20px' }}>
        <h4 className="section-headline">Platform breakdown</h4>
        <button type="button" className="btn-secondary btn-small" onClick={() => onNavigate('/compare')}>
          Compare platforms
        </button>
      </div>

      {platforms.length > 0 ? (
        <div className="platform-cards-grid">
          {platforms.map((plat) => (
            <div
              key={plat.platform}
              className="platform-mini-card"
              onClick={() => onNavigate(`/platforms/${plat.platform === 'twitter' ? 'x' : plat.platform}`)}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onNavigate(`/platforms/${plat.platform === 'twitter' ? 'x' : plat.platform}`);
                }
              }}
            >
              <div className="platform-mini-header">
                <span className={`platform-pill ${plat.platform}`}>{plat.platform}</span>
                <span className="platform-mini-count tabular-nums">{plat.count}</span>
              </div>
              <div className="platform-mini-meta tabular-nums">
                Latest: {plat.latest_time ? plat.latest_time.slice(0, 16).replace('T', ' ') + ' UTC' : 'N/A'}
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div style={{ fontSize: '12.5px', color: 'var(--color-text-muted)' }}>
          No platform records in the selected scope.
        </div>
      )}
    </div>
  );

  const inspectorContent = (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
      <div>
        <div className="section-headline-row" style={{ marginBottom: '8px' }}>
          <h4 className="section-headline">Coverage & gaps</h4>
        </div>
        {overview?.gaps?.length > 0 ? (
          overview.gaps.map((g, idx) => (
            <div key={idx} className="inspector-box" style={{ marginBottom: '8px' }}>
              <strong style={{ fontSize: '12px', color: 'var(--color-warning)' }}>{g.kind}</strong>
              <div style={{ fontSize: '12px', color: 'var(--color-text-main)', marginTop: '2px' }}>{g.detail}</div>
            </div>
          ))
        ) : (
          <div className="inspector-box">
            <span style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
              {totalEvents > 0 ? 'All eligible events in scope annotated.' : 'Awaiting ingested records.'}
            </span>
          </div>
        )}
      </div>

      <div>
        <div className="section-headline-row" style={{ marginBottom: '8px' }}>
          <h4 className="section-headline">Top attention alerts</h4>
          <button type="button" className="btn-secondary btn-small" onClick={() => onNavigate('/alerts')}>
            View all
          </button>
        </div>

        {alertItems.length > 0 ? (
          alertItems.slice(0, 3).map((alt, i) => (
            <div
              key={alt.alert_id || i}
              className="alert-inspector-card"
              onClick={() => onSelectAlert(alt.alert_id)}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onSelectAlert(alt.alert_id);
                }
              }}
              style={{ marginBottom: '10px' }}
            >
              <div className="alert-inspector-top">
                <strong style={{ fontSize: '13px', color: 'var(--color-navy-heading)' }}>
                  {alt.topic_label || alt.topic}
                </strong>
                <span className={`attention-badge ${(alt.threat_level || alt.severity || 'low').toLowerCase()} tabular-nums`}>
                  {alt.attention_score}/100
                </span>
              </div>
              <p className="alert-inspector-signal">
                {(alt.reasons && alt.reasons[0]) || 'Click to inspect signal breakdown and Patient Zero.'}
              </p>
            </div>
          ))
        ) : (
          <div className="inspector-box">
            <span style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
              No alert clusters computed for this snapshot yet.
            </span>
          </div>
        )}
      </div>
    </div>
  );

  return (
    <div className="screen-container">
      <div className="screen-header">
        <div className="screen-route-meta">
          <span className="route-pill">/overview</span>
          <span className="section-kicker">Workspace Overview</span>
        </div>
        <h1 className="screen-title">Workspace intelligence overview</h1>
        <p className="screen-subtitle">
          Coverage, daily arrivals, platform volume, and prioritized attention alerts for the active dataset version.
        </p>
      </div>

      <ScreenCard
        scopeFilters={[`Version: ${datasetVersion}`, `Window: ${dateRange}`, `Lang: ${language}`]}
        coverageLabel={`${annotatedCount} / ${totalEvents} annotated (${coveragePct}%)`}
        errorNotice={errorNotice}
        isLoading={isLoading}
        metricCards={[
          { label: 'Eligible events', value: totalEvents.toLocaleString(), sub: `${annotatedCount} annotated` },
          { label: 'Trend spikes', value: spikeCount, sub: trends?.served_from || 'snapshot' },
          { label: 'Attention alerts', value: openAlerts, sub: `${platforms.length} active platforms` },
        ]}
        emptyState={
          isEmptyFilter ? (
            <div className="empty-data-state">
              <div className="empty-data-title">No events match the current filters</div>
              <p className="empty-data-desc">
                No records found in version <code>{datasetVersion}</code> for the selected date/language filters.
              </p>
              <div className="empty-actions">
                <button type="button" className="btn-secondary" onClick={resetFilters}>
                  Reset filters
                </button>
                <button type="button" className="btn-primary" onClick={() => onNavigate('/sources')}>
                  Ingest or import data
                </button>
              </div>
            </div>
          ) : null
        }
        primaryContent={primaryContent}
        inspectorContent={inspectorContent}
        evidenceColumns={['Timestamp (UTC)', 'Platform', 'Actor & Excerpt']}
        evidenceRows={evidenceRows}
        evidenceTitle={`Evidence sample (${evidenceItems.length} of ${totalEvents} eligible)`}
        onRowClick={(row, el) => {
          triggerRef.current = el;
          setSelectedRecord(row.record);
        }}
      />

      <EvidenceDrawer
        isOpen={Boolean(selectedRecord)}
        title="Event Record Evidence"
        onClose={() => setSelectedRecord(null)}
        triggerRef={triggerRef}
      >
        {selectedRecord && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '13px' }}>
            <div><strong>Event ID:</strong> <code>{selectedRecord.event_id}</code></div>
            <div><strong>Platform:</strong> <span className={`platform-pill ${selectedRecord.platform}`}>{selectedRecord.platform}</span></div>
            <div><strong>Actor:</strong> <code>{selectedRecord.actor_ref || 'Unavailable (missing actor_ref)'}</code></div>
            <div><strong>Timestamp:</strong> <span className="tabular-nums">{selectedRecord.timestamp}</span></div>
            <div>
              <strong>NLP Enrichment:</strong>{' '}
              <code>lang={selectedRecord.detected_language}</code> · <code>sentiment={selectedRecord.sentiment}</code> ({selectedRecord.sentiment_status})
            </div>
            <div style={{ padding: '12px', background: 'var(--color-bg-subtle)', border: '1px solid var(--color-border)', borderRadius: '6px', whiteSpace: 'pre-wrap' }}>
              {selectedRecord.text}
            </div>
          </div>
        )}
      </EvidenceDrawer>
    </div>
  );
}
