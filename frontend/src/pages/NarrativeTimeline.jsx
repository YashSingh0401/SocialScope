import React, { useState, useEffect } from 'react';
import ScreenCard from '../components/ScreenCard';
import { api } from '../services/api';
import { useFilters } from '../context/FilterContext';

export default function NarrativeTimeline({ isLoading: parentLoading = false, onNavigate }) {
  const { datasetVersion } = useFilters();
  const [narrative, setNarrative] = useState(null);
  const [selectedIdx, setSelectedIdx] = useState(0);

  useEffect(() => {
    api.getNarrative(300).then(setNarrative).catch(() => setNarrative({ stages: [], total_tracked: 0 }));
  }, [datasetVersion]);

  const stages = narrative?.stages || [];
  const totalTracked = narrative?.total_tracked ?? 0;
  const activeStage = stages[selectedIdx] || stages[0] || null;

  const evidenceRows = stages.map((st, idx) => ({
    cells: [
      <strong key="1" style={{ color: 'var(--color-navy-heading)' }}>{st.phase}</strong>,
      <span key="2" className="tabular-nums">{st.event_count} / {totalTracked} events</span>,
      <span key="3" className="tabular-nums" style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
        Neg: {(st.negative_ratio * 100).toFixed(0)}% · Pos: {(st.positive_ratio * 100).toFixed(0)}%
      </span>,
    ],
    idx,
  }));

  const primaryContent = (
    <div>
      <div className="section-headline-row">
        <h4 className="section-headline">Chronological narrative progression</h4>
        <button type="button" className="btn-secondary btn-small" onClick={() => onNavigate('/topics')}>
          Open Topic Explorer
        </button>
      </div>

      {stages.length === 0 ? (
        <div className="empty-data-state" style={{ padding: '24px' }}>
          <div className="empty-data-title">No chronological narrative stages yet</div>
          <p className="empty-data-desc">Ingest timestamped events to order narrative phases.</p>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
          {stages.map((st, idx) => (
            <button
              key={idx}
              type="button"
              className="inspector-box"
              onClick={() => setSelectedIdx(idx)}
              style={{
                textAlign: 'left',
                cursor: 'pointer',
                borderColor: idx === selectedIdx ? 'var(--color-teal)' : 'var(--color-border)',
                background: idx === selectedIdx ? 'var(--color-teal-light)' : '#ffffff',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
                <strong style={{ fontSize: '13px', color: 'var(--color-navy-heading)' }}>{st.phase}</strong>
                <span className="tabular-nums" style={{ fontSize: '12px', fontWeight: 700 }}>
                  {st.event_count} / {totalTracked} ({totalTracked > 0 ? ((st.event_count / totalTracked) * 100).toFixed(1) : '0.0'}%)
                </span>
              </div>
              <div style={{ fontSize: '12px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
                {st.description}
              </div>
              <div className="tabular-nums" style={{ fontSize: '11px', color: 'var(--color-text-subtle)', marginTop: '4px' }}>
                {st.start_time} → {st.end_time}
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );

  const inspectorContent = (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
      <h4 className="section-headline">Representative excerpts</h4>
      {activeStage?.sample_texts?.length > 0 ? (
        activeStage.sample_texts.map((txt, i) => (
          <div key={i} className="inspector-box" style={{ fontSize: '12.5px' }}>
            {txt}
          </div>
        ))
      ) : (
        <div className="inspector-box" style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
          Select a narrative stage to view sample records.
        </div>
      )}
    </div>
  );

  return (
    <div className="screen-container">
      <div className="screen-header">
        <div className="screen-route-meta">
          <span className="route-pill">/narratives</span>
          <span className="section-kicker">Lifecycle Ordering</span>
        </div>
        <h1 className="screen-title">Narrative Timeline</h1>
        <p className="screen-subtitle">
          Chronological ordering from emergence and public reaction to amplification and saturation.
        </p>
      </div>

      <ScreenCard
        scopeFilters={[`Version: ${datasetVersion}`, `Tracked: ${totalTracked}`]}
        isLoading={parentLoading && !narrative}
        metricCards={[
          { label: 'Tracked events', value: totalTracked, sub: 'UTC chronological order' },
          { label: 'Lifecycle phases', value: stages.length, sub: 'segmented windows' },
        ]}
        primaryContent={primaryContent}
        inspectorContent={inspectorContent}
        evidenceColumns={['Phase', 'Volume', 'Sentiment Mix']}
        evidenceRows={evidenceRows}
        evidenceTitle="Lifecycle phase breakdown"
        onRowClick={(row) => setSelectedIdx(row.idx)}
      />
    </div>
  );
}
