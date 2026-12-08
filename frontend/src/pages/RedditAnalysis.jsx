import React, { useState } from 'react';
import ScreenCard from '../components/ScreenCard';
import { usePlatformData } from '../hooks/usePlatformData';
import { useFilters } from '../context/FilterContext';

export default function RedditAnalysis({ workspaceId, queryString, onNavigate }) {
  const { datasetVersion, dateRange } = useFilters();
  const { data, loading, error } = usePlatformData(workspaceId, 'reddit', queryString);
  const [selectedSubreddit, setSelectedSubreddit] = useState('all');
  const [showTable, setShowTable] = useState(false);

  const metrics = data?.metrics || {};
  const subreddits = data?.subreddits_ranking || [];
  const threads = (data?.threads || []).filter(
    (t) => selectedSubreddit === 'all' || t.subreddit === selectedSubreddit
  );
  const timeline = data?.timeline || [];
  const maxDay = Math.max(...timeline.map((d) => d.posts || d.volume || 0), 1);

  const evidenceRows = (data?.evidence_list || []).map((ev) => ({
    cells: [
      <strong key="1" style={{ color: 'var(--color-navy-heading)' }}>{ev.thread_title}</strong>,
      <span key="2" className="tabular-nums">{ev.comments_in_sample} comments · Score {ev.post_score}</span>,
      <span key="3" className="tabular-nums">{ev.last_reply}</span>,
    ],
  }));

  const primaryContent = (
    <div>
      <div className="section-headline-row">
        <div>
          <h4 className="section-headline">Subreddit & thread hierarchy</h4>
          <span style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
            {threads.length} thread(s) · Replies without parent IDs carry an explicit missing-parent marker.
          </span>
        </div>
        <div className="view-controls">
          <button type="button" className={`btn-toggle-view ${!showTable ? 'active' : ''}`} onClick={() => setShowTable(false)}>
            Threads & Chart
          </button>
          <button type="button" className={`btn-toggle-view ${showTable ? 'active' : ''}`} onClick={() => setShowTable(true)}>
            Table view
          </button>
        </div>
      </div>

      {!loading && (data?.eligible_count ?? 0) === 0 ? (
        <div className="empty-data-state" style={{ padding: '24px' }}>
          <div className="empty-data-title">No Reddit records in selected scope</div>
          <p className="empty-data-desc">Ingest Reddit posts into this dataset version or widen the UTC window.</p>
          <button type="button" className="btn-secondary btn-small" onClick={() => onNavigate('/sources')}>
            Open Sources & Jobs
          </button>
        </div>
      ) : !showTable ? (
        <>
          {timeline.length > 0 && (
            <div className="chart-container" style={{ height: '150px', marginBottom: '16px' }}>
              <div className="bar-chart-series" style={{ height: '110px' }}>
                {timeline.map((pt, i) => {
                  const val = pt.posts ?? pt.volume ?? 0;
                  return (
                    <div key={i} className="bar-column" title={`${pt.day}: ${val} posts`}>
                      <span className="bar-value-tooltip tabular-nums">{val}</span>
                      <div className="bar-fill" style={{ height: `${Math.max(5, Math.round((val / maxDay) * 100))}%` }} />
                      <span className="bar-label tabular-nums">{String(pt.day).slice(5, 10)}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
            {threads.map((t) => (
              <div key={t.id} className="inspector-box">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: '8px' }}>
                  <strong style={{ fontSize: '13.5px', color: 'var(--color-navy-heading)' }}>{t.title}</strong>
                  <span className="platform-pill reddit">{t.subreddit}</span>
                </div>
                <div className="tabular-nums" style={{ fontSize: '12px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
                  <code>{t.author}</code> · Score {t.score} · {t.comments_count} comments · {t.created_at}
                </div>
                {(!t.replies || t.replies.length === 0) ? (
                  <div style={{ fontSize: '11.5px', color: 'var(--color-text-subtle)', marginTop: '6px' }}>
                    Nested replies: unavailable / missing-parent link
                  </div>
                ) : (
                  <div style={{ marginTop: '8px', paddingLeft: '12px', borderLeft: '2px solid var(--color-border)' }}>
                    {t.replies.map((r) => (
                      <div key={r.id} style={{ fontSize: '12px', marginBottom: '4px' }}>
                        <code>{r.author}</code>: {r.text}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </>
      ) : (
        <div className="evidence-table-container">
          <table className="evidence-table" aria-label="Reddit threads table">
            <thead>
              <tr>
                <th>Subreddit</th>
                <th>Posts</th>
                <th>Comments</th>
                <th>Score</th>
              </tr>
            </thead>
            <tbody>
              {subreddits.map((s, i) => (
                <tr key={i}>
                  <td><code>{s.name}</code></td>
                  <td className="tabular-nums">{s.posts}</td>
                  <td className="tabular-nums">{s.comments}</td>
                  <td className="tabular-nums">{s.score}</td>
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
      <h4 className="section-headline">Subreddits in scope</h4>
      <button
        type="button"
        className={`btn-toggle-view ${selectedSubreddit === 'all' ? 'active' : ''}`}
        onClick={() => setSelectedSubreddit('all')}
      >
        All subreddits ({subreddits.length})
      </button>
      {subreddits.map((s) => (
        <button
          key={s.name}
          type="button"
          className="inspector-box"
          onClick={() => setSelectedSubreddit(s.name)}
          style={{
            textAlign: 'left',
            cursor: 'pointer',
            borderColor: selectedSubreddit === s.name ? 'var(--color-teal)' : 'var(--color-border)',
          }}
        >
          <strong style={{ fontSize: '12.5px' }}>{s.name}</strong>
          <div className="tabular-nums" style={{ fontSize: '11.5px', color: 'var(--color-text-muted)' }}>
            {s.posts} posts · {s.comments} comments
          </div>
        </button>
      ))}
    </div>
  );

  return (
    <div className="screen-container">
      <div className="screen-header">
        <div className="screen-route-meta">
          <span className="route-pill">/platforms/reddit</span>
          <span className="section-kicker">Platform Slice</span>
        </div>
        <h1 className="screen-title">Reddit Analysis</h1>
        <p className="screen-subtitle">Subreddit and thread breakdown with reply hierarchy and missing-parent markers.</p>
      </div>

      <ScreenCard
        scopeFilters={[`Platform: Reddit`, `Version: ${datasetVersion}`, `Window: ${dateRange}`]}
        coverageLabel={`${data?.annotated_count ?? 0} / ${data?.eligible_count ?? 0} annotated`}
        errorNotice={error}
        isLoading={loading}
        metricCards={[
          { label: 'Posts', value: metrics.posts ?? 0, sub: 'ingested submissions' },
          { label: 'Comments', value: metrics.comments ?? 0, sub: 'recorded replies' },
          { label: 'Subreddits', value: metrics.active_subreddits ?? subreddits.length, sub: 'active communities' },
        ]}
        primaryContent={primaryContent}
        inspectorContent={inspectorContent}
        evidenceColumns={['Thread Title', 'Volume & Score', 'Latest Activity']}
        evidenceRows={evidenceRows}
        evidenceTitle="Reddit thread evidence"
      />
    </div>
  );
}
