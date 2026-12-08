import React from 'react';
import ScreenCard from '../components/ScreenCard';
import { usePlatformData } from '../hooks/usePlatformData';
import { useFilters } from '../context/FilterContext';

export default function InstagramAnalysis({ workspaceId, queryString, onNavigate }) {
  const { datasetVersion, dateRange } = useFilters();
  const { data, loading, error } = usePlatformData(workspaceId, 'instagram', queryString);

  const metrics = data?.metrics || {};
  const formats = data?.formats_breakdown || [];
  const hashtags = data?.caption_hashtags || [];

  const evidenceRows = (data?.evidence_list || []).map((ev) => ({
    cells: [
      <div key="1">
        <strong style={{ color: 'var(--color-navy-heading)', display: 'block' }}>{ev.media_item}</strong>
        <span style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>Text-only media card: {ev.caption_excerpt}</span>
      </div>,
      <span key="2" className="platform-pill instagram">{ev.format}</span>,
      <span key="3" className="tabular-nums">
        Caption: {ev.caption_sentiment || 'Observed'} · Comments: {ev.comment_sentiment} ({ev.comments_count})
      </span>,
    ],
  }));

  const primaryContent = (
    <div>
      <div className="section-headline-row">
        <h4 className="section-headline">Media formats & separated sentiment</h4>
      </div>
      {!loading && (data?.eligible_count ?? 0) === 0 ? (
        <div className="empty-data-state" style={{ padding: '24px' }}>
          <div className="empty-data-title">No Instagram records in selected scope</div>
          <p className="empty-data-desc">Import Instagram media and comment records into this dataset version.</p>
          <button type="button" className="btn-secondary btn-small" onClick={() => onNavigate('/sources')}>
            Open Sources & Jobs
          </button>
        </div>
      ) : (
        <div className="evidence-table-container">
          <table className="evidence-table" aria-label="Instagram formats table">
            <thead>
              <tr>
                <th>Format</th>
                <th>Media Items</th>
                <th>Comment Volume</th>
                <th>Share</th>
              </tr>
            </thead>
            <tbody>
              {formats.map((f, i) => (
                <tr key={i}>
                  <td><strong>{f.format}</strong></td>
                  <td className="tabular-nums">{f.media_count}</td>
                  <td className="tabular-nums">{f.comment_volume}</td>
                  <td className="tabular-nums">{f.share}</td>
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
      <h4 className="section-headline">Caption hashtags</h4>
      {hashtags.map((h, i) => (
        <div key={i} className="inspector-box">
          <strong>{h.tag}</strong>
          <div className="tabular-nums" style={{ fontSize: '12px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
            {h.count} posts · {h.sentiment}
          </div>
        </div>
      ))}
    </div>
  );

  return (
    <div className="screen-container">
      <div className="screen-header">
        <div className="screen-route-meta">
          <span className="route-pill">/platforms/instagram</span>
          <span className="section-kicker">Platform Slice</span>
        </div>
        <h1 className="screen-title">Instagram Analysis</h1>
        <p className="screen-subtitle">Media format comparison with separated caption vs. comment sentiment and text-only cards.</p>
      </div>

      <ScreenCard
        scopeFilters={[`Platform: Instagram`, `Version: ${datasetVersion}`, `Window: ${dateRange}`]}
        coverageLabel={`${data?.annotated_count ?? 0} / ${data?.eligible_count ?? 0} annotated`}
        errorNotice={error}
        isLoading={loading}
        metricCards={[
          { label: 'Media items', value: metrics.media_items ?? 0, sub: 'text-only fallback supported' },
          { label: 'Collected comments', value: metrics.collected_comments ?? 0, sub: 'separated from captions' },
          { label: 'Tagged items', value: metrics.tagged_items ?? 0, sub: 'caption hashtags' },
        ]}
        primaryContent={primaryContent}
        inspectorContent={inspectorContent}
        evidenceColumns={['Text-Only Media Card', 'Format', 'Caption vs Comment Sentiment']}
        evidenceRows={evidenceRows}
        evidenceTitle="Instagram media evidence"
      />
    </div>
  );
}
