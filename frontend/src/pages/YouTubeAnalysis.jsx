import React, { useState } from 'react';
import ScreenCard from '../components/ScreenCard';
import { usePlatformData } from '../hooks/usePlatformData';
import { useFilters } from '../context/FilterContext';

export default function YouTubeAnalysis({ workspaceId, queryString, onNavigate }) {
  const { datasetVersion, dateRange } = useFilters();
  const { data, loading, error } = usePlatformData(workspaceId, 'youtube', queryString);
  const [showTable, setShowTable] = useState(false);

  const metrics = data?.metrics || {};
  const videos = data?.videos_ranking || [];
  const themes = data?.themes || [];
  const timeline = data?.timeline || [];
  const maxVal = Math.max(...timeline.map((d) => d.arrivals || d.volume || 0), 1);

  const evidenceRows = (data?.evidence_list || []).map((ev) => ({
    cells: [
      <strong key="1" style={{ color: 'var(--color-navy-heading)' }}>{ev.video_title}</strong>,
      <span key="2">{ev.channel}</span>,
      <span key="3" className="tabular-nums">
        {ev.collected_comments > 0 ? `${ev.collected_comments} comments` : 'Comments disabled / unavailable'} · {Number(ev.view_count || 0).toLocaleString()} views
      </span>,
    ],
  }));

  const primaryContent = (
    <div>
      <div className="section-headline-row">
        <div>
          <h4 className="section-headline">Channel & video arrivals</h4>
          <span style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
            Top-level vs reply counts; videos without comment access carry an explicit availability label.
          </span>
        </div>
        <div className="view-controls">
          <button type="button" className={`btn-toggle-view ${!showTable ? 'active' : ''}`} onClick={() => setShowTable(false)}>
            Chart & Videos
          </button>
          <button type="button" className={`btn-toggle-view ${showTable ? 'active' : ''}`} onClick={() => setShowTable(true)}>
            Table view
          </button>
        </div>
      </div>

      {!loading && (data?.eligible_count ?? 0) === 0 ? (
        <div className="empty-data-state" style={{ padding: '24px' }}>
          <div className="empty-data-title">No YouTube records in selected scope</div>
          <p className="empty-data-desc">Ingest YouTube videos or comments via scripts.ingest_live or Sources & Jobs.</p>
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
                  const val = pt.arrivals ?? pt.volume ?? 0;
                  return (
                    <div key={i} className="bar-column" title={`${pt.day}: ${val} records`}>
                      <span className="bar-value-tooltip tabular-nums">{val}</span>
                      <div className="bar-fill" style={{ height: `${Math.max(5, Math.round((val / maxVal) * 100))}%` }} />
                      <span className="bar-label tabular-nums">{String(pt.day).slice(5, 10)}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {videos.map((v) => (
              <div key={v.video_id} className="inspector-box">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: '8px' }}>
                  <strong style={{ fontSize: '13px', color: 'var(--color-navy-heading)' }}>{v.title}</strong>
                  <span className={`badge-status ${v.comments > 0 ? 'ready' : 'unassigned'}`}>
                    {v.comments > 0 ? `${v.comments} comments` : 'Comments disabled / unavailable'}
                  </span>
                </div>
                <div className="tabular-nums" style={{ fontSize: '12px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
                  Channel: <strong>{v.channel}</strong> · Views: {Number(v.views || 0).toLocaleString()} · {v.observation_time}
                </div>
              </div>
            ))}
          </div>
        </>
      ) : (
        <div className="evidence-table-container">
          <table className="evidence-table" aria-label="YouTube videos table">
            <thead>
              <tr>
                <th>Video Title</th>
                <th>Channel</th>
                <th>Views</th>
                <th>Comments</th>
              </tr>
            </thead>
            <tbody>
              {videos.map((v, i) => (
                <tr key={i}>
                  <td>{v.title}</td>
                  <td>{v.channel}</td>
                  <td className="tabular-nums">{Number(v.views || 0).toLocaleString()}</td>
                  <td className="tabular-nums">{v.comments > 0 ? v.comments : 'Unavailable'}</td>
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
      <h4 className="section-headline">Comment themes</h4>
      {themes.length > 0 ? themes.map((th, i) => (
        <div key={i} className="inspector-box">
          <strong style={{ fontSize: '12.5px' }}>{th.theme}</strong>
          <div className="tabular-nums" style={{ fontSize: '11.5px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
            {th.count} items · {th.sentiment}
          </div>
          <div style={{ fontSize: '12px', marginTop: '4px' }}>{th.sample}</div>
        </div>
      )) : (
        <div className="inspector-box" style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
          No comment themes extracted yet.
        </div>
      )}
    </div>
  );

  return (
    <div className="screen-container">
      <div className="screen-header">
        <div className="screen-route-meta">
          <span className="route-pill">/platforms/youtube</span>
          <span className="section-kicker">Platform Slice</span>
        </div>
        <h1 className="screen-title">YouTube Analysis</h1>
        <p className="screen-subtitle">Channel and video grouping with comment themes, reply counts, and availability flags.</p>
      </div>

      <ScreenCard
        scopeFilters={[`Platform: YouTube`, `Version: ${datasetVersion}`, `Window: ${dateRange}`]}
        coverageLabel={`${data?.annotated_count ?? 0} / ${data?.eligible_count ?? 0} annotated`}
        errorNotice={error}
        isLoading={loading}
        metricCards={[
          { label: 'Videos / items', value: metrics.videos ?? 0, sub: 'ingested records' },
          { label: 'Top-level comments', value: metrics.collected_comments ?? 0, sub: `${metrics.reply_count ?? 0} replies` },
        ]}
        primaryContent={primaryContent}
        inspectorContent={inspectorContent}
        evidenceColumns={['Video Title', 'Channel', 'Comments & Views']}
        evidenceRows={evidenceRows}
        evidenceTitle="YouTube records"
      />
    </div>
  );
}
