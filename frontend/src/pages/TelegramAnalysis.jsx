import React from 'react';
import ScreenCard from '../components/ScreenCard';
import { usePlatformData } from '../hooks/usePlatformData';
import { useFilters } from '../context/FilterContext';

export default function TelegramAnalysis({ workspaceId, queryString, onNavigate }) {
  const { datasetVersion, dateRange } = useFilters();
  const { data, loading, error } = usePlatformData(workspaceId, 'telegram', queryString);

  const metrics = data?.metrics || {};
  const channels = data?.channels_ranking || [];
  const forwards = data?.forward_origins || [];

  const evidenceRows = (data?.evidence_list || []).map((ev) => ({
    cells: [
      <code key="1">{ev.channel}</code>,
      <span key="2" className="tabular-nums">{ev.observed_time}</span>,
      <span key="3">{ev.has_forward ? `Forwarded from ${ev.origin}: ` : ''}{ev.message_excerpt}</span>,
    ],
  }));

  const primaryContent = (
    <div>
      <div className="section-headline-row">
        <h4 className="section-headline">Channel activity & recorded forwards</h4>
      </div>

      {!loading && (data?.eligible_count ?? 0) === 0 ? (
        <div className="empty-data-state" style={{ padding: '24px' }}>
          <div className="empty-data-title">No Telegram records in selected scope</div>
          <p className="empty-data-desc">Ingest Telegram channel messages or bot updates to inspect forward chains.</p>
          <button type="button" className="btn-secondary btn-small" onClick={() => onNavigate('/sources')}>
            Open Sources & Jobs
          </button>
        </div>
      ) : (
        <div className="evidence-table-container">
          <table className="evidence-table" aria-label="Telegram forward chains">
            <thead>
              <tr>
                <th>Origin Channel</th>
                <th>Receiving Channel</th>
                <th>Forwards</th>
                <th>Lag</th>
              </tr>
            </thead>
            <tbody>
              {forwards.map((f, i) => (
                <tr key={i}>
                  <td><code>{f.origin}</code></td>
                  <td><code>{f.receiving}</code></td>
                  <td className="tabular-nums">{f.forward_count}</td>
                  <td className="tabular-nums">{f.time_lag}</td>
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
      <h4 className="section-headline">Channels ranked</h4>
      {channels.map((c, i) => (
        <div key={i} className="inspector-box">
          <code>{c.channel}</code>
          <div className="tabular-nums" style={{ fontSize: '12px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
            {c.messages} messages · {c.forwards} forwards
          </div>
        </div>
      ))}
    </div>
  );

  return (
    <div className="screen-container">
      <div className="screen-header">
        <div className="screen-route-meta">
          <span className="route-pill">/platforms/telegram</span>
          <span className="section-kicker">Platform Slice</span>
        </div>
        <h1 className="screen-title">Telegram Analysis</h1>
        <p className="screen-subtitle">Broadcast channel activity and recorded forward propagation chains.</p>
      </div>

      <ScreenCard
        scopeFilters={[`Platform: Telegram`, `Version: ${datasetVersion}`, `Window: ${dateRange}`]}
        coverageLabel={`${data?.annotated_count ?? 0} / ${data?.eligible_count ?? 0} annotated`}
        errorNotice={error}
        isLoading={loading}
        metricCards={[
          { label: 'Channels', value: metrics.channels ?? 0, sub: 'monitored sources' },
          { label: 'Messages', value: metrics.messages ?? 0, sub: 'broadcasts ingested' },
          { label: 'Recorded forwards', value: metrics.recorded_forwards ?? 0, sub: 'traceable origins' },
        ]}
        primaryContent={primaryContent}
        inspectorContent={inspectorContent}
        evidenceColumns={['Channel', 'Observed Time', 'Message Excerpt']}
        evidenceRows={evidenceRows}
        evidenceTitle="Telegram broadcast evidence"
      />
    </div>
  );
}
