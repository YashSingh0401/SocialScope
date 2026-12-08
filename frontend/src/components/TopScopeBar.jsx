import React from 'react';
import { useFilters } from '../context/FilterContext';

export default function TopScopeBar({
  isConnected,
  datasets = [],
  onOpenSources,
  onRefresh,
}) {
  const {
    datasetVersion,
    setDatasetVersion,
    mode,
    setMode,
    dateRange,
    setDateRange,
    language,
    setLanguage,
    timezone,
    setTimezone,
    triggerRefresh,
  } = useFilters();

  const handleRefresh = () => {
    if (onRefresh) onRefresh();
    else triggerRefresh();
  };

  return (
    <header className="top-scope-bar" role="banner">
      <div className="scope-selectors">
        {/* Live Dataset Version Selector */}
        <div className="scope-control">
          <label htmlFor="dataset-select">Dataset</label>
          <select
            id="dataset-select"
            className="scope-select"
            value={datasetVersion}
            onChange={(e) => setDatasetVersion(e.target.value)}
          >
            <option value="">Choose dataset...</option>
            <option value="live-stream">live-stream (Continuous Ingest)</option>
            {datasets.map((ds) => {
              const ver = ds.active_version_id || ds.dataset_id;
              return (
                <option key={ds.dataset_id} value={ver}>
                  {ds.name} ({ds.version_count || 1} ver)
                </option>
              );
            })}
          </select>
        </div>

        {/* Mode Toggle: Snapshot vs Live */}
        <div className="scope-control">
          <label>Mode</label>
          <div className="mode-toggle-group" role="radiogroup" aria-label="Stream Mode">
            <button
              type="button"
              className={`mode-toggle-btn ${mode === 'snapshot' ? 'active' : ''}`}
              onClick={() => setMode('snapshot')}
              aria-checked={mode === 'snapshot'}
              role="radio"
            >
              Snapshot
            </button>
            <button
              type="button"
              className={`mode-toggle-btn ${mode === 'live' ? 'active' : ''}`}
              onClick={() => setMode('live')}
              aria-checked={mode === 'live'}
              role="radio"
            >
              Live
            </button>
          </div>
        </div>

        {/* Date Range Selector */}
        <div className="scope-control">
          <label htmlFor="daterange-select">Window</label>
          <select
            id="daterange-select"
            className="scope-select"
            value={dateRange}
            onChange={(e) => setDateRange(e.target.value)}
          >
            <option value="all">All available UTC</option>
            <option value="last-24-hours">Last 24 hours</option>
            <option value="last-7-days">Last 7 days</option>
            <option value="last-30-days">Last 30 days</option>
          </select>
        </div>

        {/* Language Selector */}
        <div className="scope-control">
          <label htmlFor="language-select">Lang</label>
          <select
            id="language-select"
            className="scope-select"
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
          >
            <option value="all">All languages</option>
            <option value="en">English (en)</option>
            <option value="hi">Hindi (hi)</option>
            <option value="und">Undetermined (und)</option>
          </select>
        </div>

        {/* Timezone Selector */}
        <div className="scope-control">
          <label htmlFor="tz-select">TZ</label>
          <select
            id="tz-select"
            className="scope-select"
            value={timezone}
            onChange={(e) => setTimezone(e.target.value)}
          >
            <option value="UTC">UTC (+00:00)</option>
            <option value="Local">Local (+05:30)</option>
          </select>
        </div>
      </div>

      <div className="top-scope-actions">
        <span
          className={`status-badge-live ${isConnected ? 'online' : 'offline'}`}
          title={isConnected ? 'Connected to authenticated SocialScope API' : 'API disconnected or unavailable'}
        >
          <span className="pulse-indicator" />
          {isConnected ? 'Connected' : 'Disconnected'}
        </span>

        <button
          type="button"
          className="btn-secondary btn-small"
          onClick={handleRefresh}
          title="Refresh current data view"
          aria-label="Refresh view"
        >
          Refresh
        </button>

        <button
          type="button"
          className="btn-primary btn-small"
          onClick={onOpenSources}
          title="Manage datasets, imports, and background jobs"
        >
          Sources & Jobs
        </button>
      </div>
    </header>
  );
}
