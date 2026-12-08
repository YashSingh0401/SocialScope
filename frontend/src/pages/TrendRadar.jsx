import React, { useState } from 'react';
import ScreenCard from '../components/ScreenCard';
import { useFilters } from '../context/FilterContext';

export default function TrendRadar({ trends, topics, isLoading = false, errorNotice = '', onNavigate }) {
  const { datasetVersion, dateRange } = useFilters();
  const [showChartTable, setShowChartTable] = useState(false);

  const timelinePoints = trends?.timeline || [];
  const spikes = trends?.spike_alerts || [];
  const topicList = topics?.topics || [];

  const totalObserved = timelinePoints.reduce((acc, p) => acc + (p.volume_now || 0), 0);
  const maxVal = Math.max(
    ...timelinePoints.map((p) => Math.max(p.volume_now || 0, p.volume_baseline || 0)),
    1
  );

  const evidenceRows = timelinePoints.map((p) => ({
    cells: [
      <code key="1" className="tabular-nums">{String(p.day).slice(0, 10)}</code>,
      <span key="2" className="tabular-nums">
        <strong>{p.volume_now}</strong> vs baseline {Number(p.volume_baseline).toFixed(1)}
      </span>,
      <span key="3" className="tabular-nums">
        <span className={`badge-status ${p.is_spike ? 'pending' : 'unassigned'}`}>
          {p.is_spike ? 'SPIKE' : 'Normal'} ({(p.growth_rate * 100).toFixed(0)}%)
        </span>
      </span>,
    ],
  }));

  const primaryContent = (
    <div>
      <div className="section-headline-row">
        <div>
          <h4 className="section-headline">Observed volume vs. EWMA baseline</h4>
          <span style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
            {timelinePoints.length > 0
              ? `Snapshot run ${trends?.run_id ? trends.run_id.slice(0, 8) : 'live'} comparing daily volume against moving baseline.`
              : 'No trend buckets computed for this snapshot.'}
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

      {timelinePoints.length === 0 ? (
        <div className="empty-data-state" style={{ padding: '24px' }}>
          <div className="empty-data-title">No trend timeline available</div>
          <p className="empty-data-desc">Import or ingest events to compute EWMA volume baselines.</p>
        </div>
      ) : !showChartTable ? (
        <div className="chart-container" aria-label="Observed volume vs baseline plot">
          <div className="bar-chart-series">
            {timelinePoints.map((pt, idx) => {
              const obsPct = Math.round(((pt.volume_now || 0) / maxVal) * 100);
              const basePct = Math.round(((pt.volume_baseline || 0) / maxVal) * 100);
              return (
                <div key={idx} className="bar-column" title={`${pt.day}: ${pt.volume_now} observed vs ${Number(pt.volume_baseline).toFixed(1)} baseline`}>
                  <span className="bar-value-tooltip tabular-nums">{pt.volume_now}</span>
                  <div style={{ display: 'flex', alignItems: 'flex-end', gap: '3px', height: '100%', width: '100%', justifyContent: 'center' }}>
                    <div className="bar-fill" style={{ height: `${Math.max(3, basePct)}%`, background: '#94a3b8', width: '40%' }} />
                    <div className="bar-fill" style={{ height: `${Math.max(4, obsPct)}%`, background: pt.is_spike ? '#b91c1c' : 'var(--color-teal)', width: '40%' }} />
                  </div>
                  <span className="bar-label tabular-nums">{String(pt.day).slice(5, 10)}</span>
                </div>
              );
            })}
          </div>
          <div style={{ display: 'flex', gap: '16px', marginTop: '8px', fontSize: '11.5px', color: 'var(--color-text-muted)' }}>
            <span>Teal / Red: Observed count</span>
            <span>Slate: Moving baseline</span>
          </div>
        </div>
      ) : (
        <div className="evidence-table-container">
          <table className="evidence-table" aria-label="Trend buckets table">
            <thead>
              <tr>
                <th>Day (UTC)</th>
                <th>Observed</th>
                <th>Baseline</th>
                <th>Growth</th>
                <th>Flag</th>
              </tr>
            </thead>
            <tbody>
              {timelinePoints.map((pt, i) => (
                <tr key={i}>
                  <td className="tabular-nums"><code>{String(pt.day).slice(0, 10)}</code></td>
                  <td className="tabular-nums">{pt.volume_now}</td>
                  <td className="tabular-nums">{Number(pt.volume_baseline).toFixed(2)}</td>
                  <td className="tabular-nums">{(pt.growth_rate * 100).toFixed(1)}%</td>
                  <td>{pt.is_spike ? 'Spike' : 'Normal'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );

  const inspectorContent = (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
      <h4 className="section-headline">Spike summary & active topics</h4>
      <div className="inspector-box">
        <div style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>Active spike windows</div>
        <div className="tabular-nums" style={{ fontSize: '20px', fontWeight: 700, color: spikes.length > 0 ? 'var(--color-danger)' : 'var(--color-navy-heading)' }}>
          {spikes.length} / {timelinePoints.length} days
        </div>
      </div>

      {topicList.slice(0, 4).map((t) => (
        <div key={t.topic_id} className="inspector-box">
          <strong style={{ fontSize: '12.5px', color: 'var(--color-navy-heading)' }}>{t.label}</strong>
          <div className="tabular-nums" style={{ fontSize: '12px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
            {t.size} events ({totalObserved > 0 ? ((t.size / totalObserved) * 100).toFixed(1) : '0.0'}% of window)
          </div>
        </div>
      ))}

      <button type="button" className="btn-secondary btn-small" onClick={() => onNavigate('/topics')}>
        Open Topic Explorer
      </button>
    </div>
  );

  return (
    <div className="screen-container">
      <div className="screen-header">
        <div className="screen-route-meta">
          <span className="route-pill">/trends</span>
          <span className="section-kicker">Velocity & Spikes</span>
        </div>
        <h1 className="screen-title">Trend Radar</h1>
        <p className="screen-subtitle">
          Compares observed UTC daily counts against historical moving baselines from the published snapshot.
        </p>
      </div>

      <ScreenCard
        scopeFilters={[`Version: ${datasetVersion}`, `Window: ${dateRange}`]}
        coverageLabel={`${timelinePoints.length} day buckets`}
        errorNotice={errorNotice}
        isLoading={isLoading}
        metricCards={[
          { label: 'Observed events', value: totalObserved.toLocaleString(), sub: `${timelinePoints.length} buckets` },
          { label: 'Spike days flagged', value: spikes.length, sub: `of ${timelinePoints.length} days` },
          { label: 'Clustered topics', value: topicList.length, sub: trends?.served_from || 'snapshot' },
        ]}
        primaryContent={primaryContent}
        inspectorContent={inspectorContent}
        evidenceColumns={['Day (UTC)', 'Observed vs Baseline', 'Status']}
        evidenceRows={evidenceRows}
        evidenceTitle="Daily trend buckets"
      />
    </div>
  );
}
