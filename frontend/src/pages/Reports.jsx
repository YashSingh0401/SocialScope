import React, { useState } from 'react';
import ScreenCard from '../components/ScreenCard';
import { api } from '../services/api';

export default function Reports({ workspaceId, datasetVersion, alertsData, onNavigate }) {
  const [selectedSections, setSelectedSections] = useState({
    summary: true,
    attribution: true,
    cib: true,
    amplifiers: true,
    verdict: true,
    evidence: true,
  });
  const [format, setFormat] = useState('markdown');
  const [exportJob, setExportJob] = useState(null);
  const [downloadedContent, setDownloadedContent] = useState('');
  const [error, setError] = useState('');
  const [isExporting, setIsExporting] = useState(false);

  const firstAlertId = alertsData?.alerts?.[0]?.alert_id || null;
  const activeSections = Object.entries(selectedSections)
    .filter(([, v]) => v)
    .map(([k]) => k);

  const handleGenerate = async () => {
    setIsExporting(true);
    setError('');
    try {
      const res = await api.v1CreateReport(workspaceId, {
        dataset_version: datasetVersion || null,
        alert_id: firstAlertId,
        sections: activeSections,
        format,
      });
      setExportJob(res);
      setDownloadedContent(res.markdown || '');
    } catch (err) {
      setError(err.message || 'Export job failed');
    } finally {
      setIsExporting(false);
    }
  };

  const handleDownload = async () => {
    if (!exportJob?.download_url) return;
    setError('');
    try {
      const content = await api.v1DownloadReport(exportJob.download_url);
      const text = typeof content === 'string' ? content : JSON.stringify(content, null, 2);
      setDownloadedContent(text);
    } catch (err) {
      setError(err.message || 'Download failed or token expired');
    }
  };

  const primaryContent = (
    <div>
      <div className="section-headline-row">
        <div>
          <h4 className="section-headline">Version-pinned brief preview</h4>
          <span style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
            Dataset Version: <code>{datasetVersion || 'unpinned'}</code>
          </span>
        </div>
        <div style={{ display: 'flex', gap: '8px' }}>
          <button type="button" className="btn-primary btn-small" onClick={handleGenerate} disabled={isExporting}>
            {isExporting ? 'Generating...' : 'Create Export Job'}
          </button>
          {exportJob?.download_url && (
            <button type="button" className="btn-secondary btn-small" onClick={handleDownload}>
              Verify & Download Link
            </button>
          )}
        </div>
      </div>

      {error && <div className="state-banner error" style={{ marginBottom: '12px', borderRadius: '4px' }}>{error}</div>}

      {exportJob && (
        <div className="inspector-box" style={{ marginBottom: '12px', fontSize: '12px' }}>
          <div><strong>Export ID:</strong> <code>{exportJob.export_id}</code> · Status: <strong>{exportJob.status}</strong></div>
          <div><strong>Short-lived token expires:</strong> <span className="tabular-nums">{exportJob.download_token_expires_at}</span></div>
        </div>
      )}

      {downloadedContent ? (
        <pre style={{ padding: '16px', background: 'var(--color-bg-subtle)', border: '1px solid var(--color-border)', borderRadius: '6px', whiteSpace: 'pre-wrap', fontSize: '12.5px', fontFamily: 'var(--font-mono)' }}>
          {downloadedContent}
        </pre>
      ) : (
        <div className="empty-data-state" style={{ padding: '24px' }}>
          <div className="empty-data-title">No report generated yet</div>
          <p className="empty-data-desc">Click Create Export Job to compile a version-pinned brief and generate a short-lived download link.</p>
        </div>
      )}
    </div>
  );

  const inspectorContent = (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
      <h4 className="section-headline">Export configuration</h4>
      <div className="auth-form-field">
        <label htmlFor="report-format">Format</label>
        <select id="report-format" className="scope-select" value={format} onChange={(e) => setFormat(e.target.value)}>
          <option value="markdown">Markdown (.md)</option>
          <option value="json">Structured JSON (.json)</option>
        </select>
      </div>
      {Object.keys(selectedSections).map((sec) => (
        <label key={sec} style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '12.5px', cursor: 'pointer' }}>
          <input
            type="checkbox"
            checked={selectedSections[sec]}
            onChange={() => setSelectedSections((prev) => ({ ...prev, [sec]: !prev[sec] }))}
          />
          <span style={{ textTransform: 'capitalize' }}>{sec}</span>
        </label>
      ))}
    </div>
  );

  return (
    <div className="screen-container">
      <div className="screen-header">
        <div className="screen-route-meta">
          <span className="route-pill">/reports</span>
          <span className="section-kicker">Version-Pinned Exports</span>
        </div>
        <h1 className="screen-title">Intelligence Reports</h1>
        <p className="screen-subtitle">
          Creates version-pinned export jobs enforcing workspace membership and short-lived download links.
        </p>
      </div>

      <ScreenCard
        scopeFilters={[`Workspace: ${workspaceId}`, `Version: ${datasetVersion || 'none'}`]}
        metricCards={[
          { label: 'Active sections', value: `${activeSections.length} / 6`, sub: format.toUpperCase() },
          { label: 'Export status', value: exportJob?.status || 'IDLE', sub: exportJob ? 'Token issued' : 'Not generated' },
        ]}
        primaryContent={primaryContent}
        inspectorContent={inspectorContent}
      />
    </div>
  );
}
