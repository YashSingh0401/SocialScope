import React from 'react';
import ScreenCard from '../components/ScreenCard';
import { usePlatformData } from '../hooks/usePlatformData';
import { useFilters } from '../context/FilterContext';

export default function FacebookAnalysis({ workspaceId, queryString, onNavigate }) {
  const { datasetVersion, dateRange } = useFilters();
  const { data, loading, error } = usePlatformData(workspaceId, 'facebook', queryString);

  const metrics = data?.metrics || {};
  const reactionMix = data?.reaction_mix || [];
  const topics = data?.comment_topics || [];

  const evidenceRows = (data?.evidence_list || []).map((ev) => ({
    cells: [
      <strong key="1" style={{ color: 'var(--color-navy-heading)' }}>{ev.page_post}</strong>,
      <span key="2">{ev.page}</span>,
      <span key="3" className="tabular-nums">
        Reactions: {ev.reactions || 'Totals-only unavailable'} · {ev.collected_comments} comments
      </span>,
    ],
  }));

  const primaryContent = (
    <div>
      <div className="section-headline-row">
        <h4 className="section-headline">Supplied reaction types & Page posts</h4>
      </div>
      {!loading && (data?.eligible_count ?? 0) === 0 ? (
        <div className="empty-data-state" style={{ padding: '24px' }}>
          <div className="empty-data-title">No Facebook records in selected scope</div>
          <p className="empty-data-desc">Import Facebook Page posts and reaction totals into this dataset version.</p>
          <button type="button" className="btn-secondary btn-small" onClick={() => onNavigate('/sources')}>
            Open Sources & Jobs
          </button>
        </div>
      ) : reactionMix.length > 0 ? (
        <div className="evidence-table-container">
          <table className="evidence-table" aria-label="Facebook reactions breakdown">
            <thead>
              <tr>
                <th>Reaction Type</th>
                <th>Count</th>
                <th>Share</th>
              </tr>
            </thead>
            <tbody>
              {reactionMix.map((r, i) => (
                <tr key={i}>
                  <td><strong>{r.category}</strong></td>
                  <td className="tabular-nums">{Number(r.count).toLocaleString()}</td>
                  <td className="tabular-nums">{r.share}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="inspector-box">
          <strong>Totals-only reactions:</strong> Individual reaction types were not supplied in this export. Total reactions: {metrics.reported_reactions ?? 0}.
        </div>
      )}
    </div>
  );

  const inspectorContent = (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
      <h4 className="section-headline">Comment topics</h4>
      {topics.map((t, i) => (
        <div key={i} className="inspector-box">
          <strong style={{ fontSize: '12.5px' }}>{t.topic}</strong>
          <div className="tabular-nums" style={{ fontSize: '12px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
            {t.comments} comments · {t.sentiment}
          </div>
        </div>
      ))}
    </div>
  );

  return (
    <div className="screen-container">
      <div className="screen-header">
        <div className="screen-route-meta">
          <span className="route-pill">/platforms/facebook</span>
          <span className="section-kicker">Platform Slice</span>
        </div>
        <h1 className="screen-title">Facebook Analysis</h1>
        <p className="screen-subtitle">Page posts, supplied reaction breakdowns (with totals-only fallback), and comment topics.</p>
      </div>

      <ScreenCard
        scopeFilters={[`Platform: Facebook`, `Version: ${datasetVersion}`, `Window: ${dateRange}`]}
        coverageLabel={`${data?.annotated_count ?? 0} / ${data?.eligible_count ?? 0} annotated`}
        errorNotice={error}
        isLoading={loading}
        metricCards={[
          { label: 'Page posts', value: metrics.page_posts ?? 0, sub: 'public pages' },
          { label: 'Collected comments', value: metrics.collected_comments ?? 0, sub: 'topic-grouped' },
          { label: 'Reported reactions', value: Number(metrics.reported_reactions ?? 0).toLocaleString(), sub: reactionMix.length > 0 ? 'typed breakdown' : 'totals-only' },
        ]}
        primaryContent={primaryContent}
        inspectorContent={inspectorContent}
        evidenceColumns={['Page Post', 'Page Name', 'Reactions & Comments']}
        evidenceRows={evidenceRows}
        evidenceTitle="Facebook Page evidence"
      />
    </div>
  );
}
