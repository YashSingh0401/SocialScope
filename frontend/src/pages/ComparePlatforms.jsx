import React, { useState, useEffect } from 'react';
import ScreenCard from '../components/ScreenCard';
import { api } from '../services/api';

export default function ComparePlatforms({ onNavigate }) {
  const [selected, setSelected] = useState(['reddit', 'youtube', 'telegram', 'x', 'instagram', 'facebook']);
  const [data, setData] = useState(null);
  const [showTable, setShowTable] = useState(false);

  useEffect(() => {
    api.getCompare(selected.join(',')).then(setData).catch(() => {});
  }, [selected]);

  const togglePlatform = (code) => {
    setSelected((prev) => {
      if (prev.includes(code)) {
        if (prev.length <= 2) return prev;
        return prev.filter((p) => p !== code);
      }
      return [...prev, code];
    });
  };

  const series = data?.aligned_series || [];
  const coverage = data?.coverage_by_source || [];
  const maxTotal = Math.max(...series.map((s) => s.total || 0), 1);

  const evidenceRows = coverage.map((c) => ({
    cells: [
      <button key="1" type="button" className="btn-link" onClick={() => onNavigate(`/platforms/${c.code}`)}>
        {c.platform}
      </button>,
      <span key="2" className="tabular-nums">
        {c.annotated_events} / {c.eligible_events} ({c.share_annotated})
      </span>,
      <span key="3" className="tabular-nums">
        Pos {c.sentiment?.positive ?? 0} · Neu {c.sentiment?.neutral ?? 0} · Neg {c.sentiment?.negative ?? 0} ({c.dominant_tone})
      </span>,
    ],
  }));

  const allCodes = [
    { code: 'reddit', label: 'Reddit' },
    { code: 'youtube', label: 'YouTube' },
    { code: 'telegram', label: 'Telegram' },
    { code: 'x', label: 'X' },
    { code: 'instagram', label: 'Instagram' },
    { code: 'facebook', label: 'Facebook' },
  ];

  const primaryContent = (
    <div>
      <div className="section-headline-row">
        <div>
          <h4 className="section-headline">Aligned cross-platform activity</h4>
          <span style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
            Common window: {data?.common_window || 'UTC'} ({data?.covered_days ?? 0} days)
          </span>
        </div>
        <div className="view-controls">
          <button type="button" className={`btn-toggle-view ${!showTable ? 'active' : ''}`} onClick={() => setShowTable(false)}>
            Chart
          </button>
          <button type="button" className={`btn-toggle-view ${showTable ? 'active' : ''}`} onClick={() => setShowTable(true)}>
            Table view
          </button>
        </div>
      </div>

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginBottom: '14px' }}>
        {allCodes.map((p) => {
          const active = selected.includes(p.code);
          return (
            <button
              key={p.code}
              type="button"
              className={`btn-toggle-view ${active ? 'active' : ''}`}
              onClick={() => togglePlatform(p.code)}
            >
              {p.label}
            </button>
          );
        })}
      </div>

      {!showTable ? (
        <div className="chart-container">
          <div className="bar-chart-series">
            {series.map((pt, idx) => {
              const pct = Math.round(((pt.total || 0) / maxTotal) * 100);
              return (
                <div key={idx} className="bar-column" title={`${pt.date}: ${pt.total} total events`}>
                  <span className="bar-value-tooltip tabular-nums">{pt.total}</span>
                  <div className="bar-fill" style={{ height: `${Math.max(4, pct)}%` }} />
                  <span className="bar-label tabular-nums">{String(pt.date).slice(5, 10)}</span>
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        <div className="evidence-table-container">
          <table className="evidence-table" aria-label="Aligned daily counts">
            <thead>
              <tr>
                <th>Date (UTC)</th>
                {selected.map((code) => <th key={code}>{code}</th>)}
                <th>Total</th>
              </tr>
            </thead>
            <tbody>
              {series.map((pt, i) => (
                <tr key={i}>
                  <td className="tabular-nums"><code>{pt.date}</code></td>
                  {selected.map((code) => <td key={code} className="tabular-nums">{pt[code] ?? 0}</td>)}
                  <td className="tabular-nums"><strong>{pt.total}</strong></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );

  const inspectorContent = (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
      <h4 className="section-headline">Cross-platform evidence</h4>
      {(data?.evidence_records || []).slice(0, 4).map((ev, i) => (
        <div key={i} className="inspector-box" style={{ fontSize: '12px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
            <strong>{ev.platform}</strong>
            <span className="tabular-nums" style={{ color: 'var(--color-text-muted)' }}>{ev.time}</span>
          </div>
          <div style={{ marginTop: '4px' }}><code>{ev.actor}</code>: {ev.excerpt}</div>
        </div>
      ))}
    </div>
  );

  return (
    <div className="screen-container">
      <div className="screen-header">
        <div className="screen-route-meta">
          <span className="route-pill">/compare</span>
          <span className="section-kicker">Cross-Source Reconciliation</span>
        </div>
        <h1 className="screen-title">Compare Platforms</h1>
        <p className="screen-subtitle">
          Aligns UTC daily buckets and annotation denominators across selected social platforms.
        </p>
      </div>

      <ScreenCard
        scopeFilters={[`Selected: ${selected.length} platforms`, `Window: ${data?.common_window || 'UTC'}`]}
        metricCards={[
          { label: 'Sources compared', value: selected.length, sub: `${data?.covered_days ?? 0} aligned days` },
          { label: 'Total aligned volume', value: series.reduce((a, b) => a + (b.total || 0), 0), sub: 'events across window' },
        ]}
        primaryContent={primaryContent}
        inspectorContent={inspectorContent}
        evidenceColumns={['Platform', 'Annotated / Eligible', 'Sentiment Distribution']}
        evidenceRows={evidenceRows}
        evidenceTitle="Source denominators"
      />
    </div>
  );
}
