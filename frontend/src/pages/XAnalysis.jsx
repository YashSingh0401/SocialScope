import React from 'react';
import ScreenCard from '../components/ScreenCard';
import { usePlatformData } from '../hooks/usePlatformData';
import { useFilters } from '../context/FilterContext';

export default function XAnalysis({ workspaceId, queryString, onNavigate }) {
  const { datasetVersion, dateRange } = useFilters();
  const { data, loading, error } = usePlatformData(workspaceId, 'x', queryString);

  const metrics = data?.metrics || {};
  const postTypes = data?.post_types_timeline || [];
  const hashtags = data?.hashtag_activity || [];

  const evidenceRows = (data?.evidence_list || []).map((ev) => ({
    cells: [
      <span key="1" className="platform-pill x">{ev.post_type || 'Unknown'}</span>,
      <span key="2"><code>{ev.actor}</code> → <code>{ev.referenced_post || 'Unavailable'}</code></span>,
      <span key="3">{ev.post_excerpt}</span>,
    ],
  }));

  const primaryContent = (
    <div>
      <div className="section-headline-row">
        <h4 className="section-headline">Originals, quotes, replies, reposts & unknowns</h4>
      </div>
      {!loading && (data?.eligible_count ?? 0) === 0 ? (
        <div className="empty-data-state" style={{ padding: '24px' }}>
          <div className="empty-data-title">No X (Twitter) records in selected scope</div>
          <p className="empty-data-desc">Import X datasets into this version to break down post types and references.</p>
          <button type="button" className="btn-secondary btn-small" onClick={() => onNavigate('/sources')}>
            Open Sources & Jobs
          </button>
        </div>
      ) : (
        <div className="evidence-table-container">
          <table className="evidence-table" aria-label="X post types by day">
            <thead>
              <tr>
                <th>Day (UTC)</th>
                <th>Original</th>
                <th>Reply</th>
                <th>Repost</th>
                <th>Quote</th>
                <th>Unknown</th>
              </tr>
            </thead>
            <tbody>
              {postTypes.map((row, i) => (
                <tr key={i}>
                  <td className="tabular-nums"><code>{row.day}</code></td>
                  <td className="tabular-nums">{row.original ?? 0}</td>
                  <td className="tabular-nums">{row.reply ?? 0}</td>
                  <td className="tabular-nums">{row.repost ?? 0}</td>
                  <td className="tabular-nums">{row.quote ?? 0}</td>
                  <td className="tabular-nums">{row.unknown ?? 0}</td>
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
      <h4 className="section-headline">Hashtag activity</h4>
      {hashtags.map((h, i) => (
        <div key={i} className="inspector-box">
          <strong>{h.tag}</strong>
          <div className="tabular-nums" style={{ fontSize: '12px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
            {h.matched_posts} posts · {h.growth} · {h.sentiment}
          </div>
        </div>
      ))}
    </div>
  );

  return (
    <div className="screen-container">
      <div className="screen-header">
        <div className="screen-route-meta">
          <span className="route-pill">/platforms/x</span>
          <span className="section-kicker">Platform Slice</span>
        </div>
        <h1 className="screen-title">X (Twitter) Analysis</h1>
        <p className="screen-subtitle">Breaks posts into originals, quotes, replies, reposts, and unknown/unavailable references.</p>
      </div>

      <ScreenCard
        scopeFilters={[`Platform: X`, `Version: ${datasetVersion}`, `Window: ${dateRange}`]}
        coverageLabel={`${data?.annotated_count ?? 0} / ${data?.eligible_count ?? 0} annotated`}
        errorNotice={error}
        isLoading={loading}
        metricCards={[
          { label: 'Original posts', value: metrics.original_posts ?? 0, sub: 'root posts' },
          { label: 'Replies', value: metrics.replies ?? 0, sub: 'thread responses' },
          { label: 'Reposts', value: metrics.reposts ?? 0, sub: 'amplification relays' },
        ]}
        primaryContent={primaryContent}
        inspectorContent={inspectorContent}
        evidenceColumns={['Post Type', 'Actor & Reference', 'Excerpt']}
        evidenceRows={evidenceRows}
        evidenceTitle="X post evidence"
      />
    </div>
  );
}
