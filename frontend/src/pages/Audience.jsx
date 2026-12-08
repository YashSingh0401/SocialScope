import React, { useState } from 'react';
import ScreenCard from '../components/ScreenCard';
import { useFilters } from '../context/FilterContext';

export default function Audience({ overview, isLoading = false, onNavigate }) {
  const { datasetVersion, setLanguage } = useFilters();
  const [showTable, setShowTable] = useState(false);

  const totalEvents = overview?.eligible_count ?? overview?.total ?? 0;
  const languages = overview?.languages || [];
  const platforms = overview?.platforms || [];

  const undCount = languages.find((l) => l.label === 'und' || l.label === 'pending')?.count ?? 0;
  const knownLangCount = Math.max(0, totalEvents - undCount);
  const maxLang = Math.max(...languages.map((l) => l.count || 0), 1);

  const coverageRows = [
    {
      attribute: 'Language (ISO 639-1)',
      known: knownLangCount,
      unknown: undCount,
      note: 'langid + Unicode script fallback; undetermined kept in denominator',
    },
    {
      attribute: 'Platform Source',
      known: totalEvents,
      unknown: 0,
      note: 'Canonical ingest origin verified',
    },
    {
      attribute: 'Demographic Age / Gender Cohort',
      known: 0,
      unknown: totalEvents,
      note: 'Suppressed: not supplied in public social metadata',
    },
  ];

  const evidenceRows = coverageRows.map((row) => {
    const pct = totalEvents > 0 ? ((row.known / totalEvents) * 100).toFixed(1) : '0.0';
    return {
      cells: [
        <strong key="1" style={{ color: 'var(--color-navy-heading)' }}>{row.attribute}</strong>,
        <span key="2" className="tabular-nums">{row.known} / {totalEvents} ({pct}%)</span>,
        <span key="3" style={{ color: 'var(--color-text-muted)', fontSize: '12px' }}>{row.unknown} unknown — {row.note}</span>,
      ],
    };
  });

  const primaryContent = (
    <div>
      <div className="section-headline-row">
        <div>
          <h4 className="section-headline">Observed language distribution</h4>
          <span style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
            Undetermined and pending records remain in the denominator ({totalEvents} eligible events).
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

      {languages.length === 0 ? (
        <div className="empty-data-state" style={{ padding: '24px' }}>
          <div className="empty-data-title">No language data in scope</div>
          <p className="empty-data-desc">Ingest records to inspect aggregate language coverage.</p>
        </div>
      ) : !showTable ? (
        <div className="chart-container" style={{ minHeight: '170px', height: '180px' }}>
          <div className="bar-chart-series" style={{ height: '135px' }}>
            {languages.map((lang, idx) => {
              const pctHeight = Math.round(((lang.count || 0) / maxLang) * 100);
              const share = totalEvents > 0 ? ((lang.count / totalEvents) * 100).toFixed(1) : '0.0';
              return (
                <div
                  key={idx}
                  className="bar-column"
                  onClick={() => setLanguage(lang.label === 'pending' ? 'all' : lang.label)}
                  title={`${lang.label}: ${lang.count} / ${totalEvents} (${share}%)`}
                >
                  <span className="bar-value-tooltip tabular-nums">{lang.count}</span>
                  <div className="bar-fill" style={{ height: `${Math.max(5, pctHeight)}%` }} />
                  <span className="bar-label">{lang.label}</span>
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        <div className="evidence-table-container">
          <table className="evidence-table" aria-label="Language breakdown table">
            <thead>
              <tr>
                <th>Language</th>
                <th>Count / Total</th>
                <th>Share</th>
              </tr>
            </thead>
            <tbody>
              {languages.map((l, i) => (
                <tr key={i}>
                  <td><code>{l.label}</code></td>
                  <td className="tabular-nums">{l.count} / {totalEvents}</td>
                  <td className="tabular-nums">{totalEvents > 0 ? `${((l.count / totalEvents) * 100).toFixed(1)}%` : '0.0%'}</td>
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
      <h4 className="section-headline">Platform footprint</h4>
      {platforms.length > 0 ? (
        platforms.map((p) => (
          <div key={p.platform} className="inspector-box" style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12.5px' }}>
            <span className={`platform-pill ${p.platform}`}>{p.platform}</span>
            <strong className="tabular-nums">
              {p.count} / {totalEvents} ({totalEvents > 0 ? ((p.count / totalEvents) * 100).toFixed(1) : '0.0'}%)
            </strong>
          </div>
        ))
      ) : (
        <div className="inspector-box" style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
          No platforms recorded yet.
        </div>
      )}
    </div>
  );

  return (
    <div className="screen-container">
      <div className="screen-header">
        <div className="screen-route-meta">
          <span className="route-pill">/audience</span>
          <span className="section-kicker">Aggregates & Unknowns</span>
        </div>
        <h1 className="screen-title">Audience & Language Coverage</h1>
        <p className="screen-subtitle">
          Aggregate linguistic and platform indicators with explicit unknown counts and suppressed demographics.
        </p>
      </div>

      <ScreenCard
        scopeFilters={[`Version: ${datasetVersion}`, `Eligible: ${totalEvents}`]}
        coverageLabel={`${knownLangCount} / ${totalEvents} identified`}
        isLoading={isLoading}
        metricCards={[
          { label: 'Known languages', value: `${knownLangCount} / ${totalEvents}`, sub: `${totalEvents > 0 ? ((knownLangCount / totalEvents) * 100).toFixed(1) : '0.0'}%` },
          { label: 'Undetermined / pending', value: `${undCount} / ${totalEvents}`, sub: `${totalEvents > 0 ? ((undCount / totalEvents) * 100).toFixed(1) : '0.0'}%` },
          { label: 'Active platforms', value: platforms.length, sub: 'observed sources' },
        ]}
        primaryContent={primaryContent}
        inspectorContent={inspectorContent}
        evidenceColumns={['Attribute', 'Known (Count / Denom)', 'Unknowns & Methodology']}
        evidenceRows={evidenceRows}
        evidenceTitle="Attribute completeness audit"
      />
    </div>
  );
}
