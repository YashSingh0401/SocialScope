import React, { useState, useRef } from 'react';
import ScreenCard from '../components/ScreenCard';
import EvidenceDrawer from '../components/EvidenceDrawer';
import { useFilters } from '../context/FilterContext';

export default function TopicExplorer({ topics, evidence, isLoading = false, errorNotice = '', onNavigate }) {
  const { datasetVersion } = useFilters();
  const [selectedTopicId, setSelectedTopicId] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedRecord, setSelectedRecord] = useState(null);
  const triggerRef = useRef(null);

  const topicList = topics?.topics || [];
  const totalEvents = topics?.total_events ?? 0;
  const noiseCount = topics?.noise_count ?? 0;

  const currentTopic =
    topicList.find((t) => String(t.topic_id) === String(selectedTopicId)) || topicList[0] || null;

  const evidenceItems = (evidence?.items || []).filter((item) => {
    if (!searchQuery) return true;
    return item.text?.toLowerCase().includes(searchQuery.toLowerCase());
  });

  const evidenceRows = evidenceItems.slice(0, 12).map((ev) => ({
    cells: [
      <span key="1" className={`platform-pill ${ev.platform}`}>{ev.platform}</span>,
      <span key="2" className="tabular-nums" style={{ fontSize: '12px' }}>
        <code>{ev.detected_language}</code> · {ev.sentiment}
      </span>,
      <span key="3">
        {ev.text?.slice(0, 130)}{ev.text?.length > 130 ? '...' : ''}
      </span>,
    ],
    record: ev,
  }));

  const primaryContent = (
    <div>
      <div className="section-headline-row">
        <div>
          <h4 className="section-headline">Discovered semantic clusters</h4>
          <span style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
            {topicList.length} cluster(s) · {noiseCount} unassigned/noise of {totalEvents} total events
          </span>
        </div>
        <input
          type="search"
          className="scope-input"
          placeholder="Filter example records..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          aria-label="Filter example records"
        />
      </div>

      {topicList.length === 0 ? (
        <div className="empty-data-state" style={{ padding: '24px' }}>
          <div className="empty-data-title">No topic clusters available</div>
          <p className="empty-data-desc">At least 2 related records are needed to form a topic cluster.</p>
        </div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(240px, 1fr))', gap: '10px' }}>
          {topicList.map((t) => {
            const active = currentTopic && String(t.topic_id) === String(currentTopic.topic_id);
            const share = totalEvents > 0 ? ((t.size / totalEvents) * 100).toFixed(1) : '0.0';
            return (
              <button
                key={t.topic_id}
                type="button"
                onClick={() => setSelectedTopicId(t.topic_id)}
                className="inspector-box"
                style={{
                  textAlign: 'left',
                  cursor: 'pointer',
                  borderColor: active ? 'var(--color-teal)' : 'var(--color-border)',
                  background: active ? 'var(--color-teal-light)' : '#ffffff',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: '8px' }}>
                  <strong style={{ fontSize: '13px', color: 'var(--color-navy-heading)' }}>{t.label}</strong>
                  <span className="tabular-nums" style={{ fontSize: '12px', fontWeight: 700, color: 'var(--color-teal-dark)' }}>
                    {t.size} ({share}%)
                  </span>
                </div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', marginTop: '8px' }}>
                  {(t.keywords || []).slice(0, 4).map((kw, i) => (
                    <span key={i} className="platform-pill">{kw}</span>
                  ))}
                </div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );

  const inspectorContent = (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
      <h4 className="section-headline">Cluster exemplar</h4>
      {currentTopic ? (
        <div className="inspector-box">
          <div style={{ fontSize: '12px', fontWeight: 700, color: 'var(--color-navy-heading)', marginBottom: '6px' }}>
            {currentTopic.label}
          </div>
          <div className="tabular-nums" style={{ fontSize: '11.5px', color: 'var(--color-text-muted)', marginBottom: '8px' }}>
            Size: {currentTopic.size} / {totalEvents} events
            {topics?.run_id && <> · Run: <code>{topics.run_id.slice(0, 8)}</code></>}
          </div>
          <div style={{ fontSize: '12.5px', padding: '10px', background: 'var(--color-bg-subtle)', borderRadius: '4px', border: '1px solid var(--color-border)' }}>
            {currentTopic.exemplar_text || 'No exemplar excerpt stored.'}
          </div>
        </div>
      ) : (
        <div className="inspector-box" style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
          Select a topic cluster to inspect its representative excerpt.
        </div>
      )}
      <button type="button" className="btn-secondary btn-small" onClick={() => onNavigate('/alerts')}>
        Review topic alerts
      </button>
    </div>
  );

  return (
    <div className="screen-container">
      <div className="screen-header">
        <div className="screen-route-meta">
          <span className="route-pill">/topics</span>
          <span className="section-kicker">Semantic Clustering</span>
        </div>
        <h1 className="screen-title">Topic Explorer</h1>
        <p className="screen-subtitle">
          Inspect agglomerative topic clusters, keywords, and representative records from the active snapshot.
        </p>
      </div>

      <ScreenCard
        scopeFilters={[`Version: ${datasetVersion}`, topics?.run_id ? `Run: ${topics.run_id.slice(0, 8)}` : 'Run: live']}
        coverageLabel={`${totalEvents - noiseCount} / ${totalEvents} clustered`}
        errorNotice={errorNotice}
        isLoading={isLoading}
        metricCards={[
          { label: 'Topic clusters', value: topicList.length, sub: `from ${totalEvents} events` },
          { label: 'Unassigned / noise', value: noiseCount, sub: `${totalEvents > 0 ? ((noiseCount / totalEvents) * 100).toFixed(1) : '0.0'}%` },
          { label: 'Serving source', value: topics?.served_from || 'snapshot', sub: topics?.model_version || '—' },
        ]}
        primaryContent={primaryContent}
        inspectorContent={inspectorContent}
        evidenceColumns={['Platform', 'NLP Tags', 'Example Record']}
        evidenceRows={evidenceRows}
        evidenceTitle="Sampled records in scope"
        onRowClick={(row, el) => {
          triggerRef.current = el;
          setSelectedRecord(row.record);
        }}
      />

      <EvidenceDrawer
        isOpen={Boolean(selectedRecord)}
        title="Record Detail"
        onClose={() => setSelectedRecord(null)}
        triggerRef={triggerRef}
      >
        {selectedRecord && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '13px' }}>
            <div><strong>ID:</strong> <code>{selectedRecord.event_id}</code></div>
            <div><strong>Actor:</strong> <code>{selectedRecord.actor_ref || 'missing_actor'}</code></div>
            <div><strong>Timestamp:</strong> <span className="tabular-nums">{selectedRecord.timestamp}</span></div>
            <div style={{ padding: '12px', background: 'var(--color-bg-subtle)', border: '1px solid var(--color-border)', borderRadius: '6px' }}>
              {selectedRecord.text}
            </div>
          </div>
        )}
      </EvidenceDrawer>
    </div>
  );
}
