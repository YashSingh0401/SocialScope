import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';

const FilterContext = createContext(null);

function parseHashParams() {
  const hash = window.location.hash || '';
  const qIdx = hash.indexOf('?');
  if (qIdx === -1) return new URLSearchParams();
  return new URLSearchParams(hash.slice(qIdx + 1));
}

function writeHashParams(params) {
  const hash = window.location.hash || '#/overview';
  const base = hash.split('?')[0] || '#/overview';
  const qs = params.toString();
  const nextHash = qs ? `${base}?${qs}` : base;
  if (window.location.hash !== nextHash) {
    window.history.replaceState(null, '', nextHash);
  }
}

export function FilterProvider({ children }) {
  const initial = parseHashParams();
  const [workspaceId, setWorkspaceIdState] = useState(initial.get('wid') || 'default-workspace');
  const [datasetVersion, setDatasetVersionState] = useState(initial.get('ver') || 'live-stream');
  const [mode, setMode] = useState(initial.get('mode') || 'snapshot');
  const [dateRange, setDateRangeState] = useState(initial.get('range') || 'all');
  const [language, setLanguageState] = useState(initial.get('lang') || 'all');
  const [timezone, setTimezoneState] = useState(initial.get('tz') || 'UTC');
  const [platform, setPlatformState] = useState(initial.get('plat') || '');
  const [sentiment, setSentimentState] = useState(initial.get('sent') || '');
  const [search, setSearch] = useState('');
  const [activeAlertId, setActiveAlertId] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);

  // Sync URL query params inside hash so shareable links & Back/Forward restore exact scope
  useEffect(() => {
    const p = new URLSearchParams();
    if (workspaceId) p.set('wid', workspaceId);
    if (datasetVersion) p.set('ver', datasetVersion);
    if (dateRange && dateRange !== 'all') p.set('range', dateRange);
    if (language && language !== 'all') p.set('lang', language);
    if (timezone && timezone !== 'UTC') p.set('tz', timezone);
    if (platform) p.set('plat', platform);
    if (sentiment) p.set('sent', sentiment);
    writeHashParams(p);
  }, [workspaceId, datasetVersion, dateRange, language, timezone, platform, sentiment]);

  // Restore scope on browser Back / Forward navigation
  useEffect(() => {
    const onHashChange = () => {
      const p = parseHashParams();
      if (p.has('wid')) setWorkspaceIdState(p.get('wid') || 'default-workspace');
      if (p.has('ver')) setDatasetVersionState(p.get('ver') || '');
      setDateRangeState(p.get('range') || 'all');
      setLanguageState(p.get('lang') || 'all');
      setTimezoneState(p.get('tz') || 'UTC');
      setPlatformState(p.get('plat') || '');
      setSentimentState(p.get('sent') || '');
    };
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  const setWorkspaceId = useCallback((v) => setWorkspaceIdState(v), []);
  const setDatasetVersion = useCallback((v) => setDatasetVersionState(v), []);
  const setDateRange = useCallback((v) => setDateRangeState(v), []);
  const setLanguage = useCallback((v) => setLanguageState(v), []);
  const setTimezone = useCallback((v) => setTimezoneState(v), []);
  const setPlatform = useCallback((v) => setPlatformState(v), []);
  const setSentiment = useCallback((v) => setSentimentState(v), []);

  // Compute UTC [since, until) parameters for scoped API queries
  const buildQueryParams = useCallback(() => {
    const qp = new URLSearchParams();
    if (datasetVersion) qp.set('dataset_version', datasetVersion);

    const now = new Date();
    let sinceDate = null;
    if (dateRange === 'last-24-hours') {
      sinceDate = new Date(now.getTime() - 24 * 60 * 60 * 1000);
    } else if (dateRange === 'last-7-days') {
      sinceDate = new Date(now.getTime() - 7 * 24 * 60 * 60 * 1000);
    } else if (dateRange === 'last-30-days') {
      sinceDate = new Date(now.getTime() - 30 * 24 * 60 * 60 * 1000);
    }

    if (sinceDate) {
      qp.set('since', sinceDate.toISOString());
      qp.set('until', now.toISOString());
    }
    if (language && language !== 'all') qp.set('language', language);
    if (sentiment) qp.set('sentiment', sentiment);
    if (platform) qp.set('platform', platform);
    return qp.toString();
  }, [datasetVersion, dateRange, language, sentiment, platform]);

  const queryString = buildQueryParams();
  const cacheKey = `${workspaceId}|${queryString}|${refreshKey}`;

  const resetFilters = () => {
    setLanguageState('all');
    setSentimentState('');
    setPlatformState('');
    setSearch('');
  };

  const clearPlatformFilters = () => {
    setPlatformState('');
  };

  const triggerRefresh = () => setRefreshKey((k) => k + 1);

  return (
    <FilterContext.Provider
      value={{
        workspaceId,
        setWorkspaceId,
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
        platform,
        setPlatform,
        sentiment,
        setSentiment,
        search,
        setSearch,
        activeAlertId,
        setActiveAlertId,
        queryString,
        cacheKey,
        resetFilters,
        clearPlatformFilters,
        refreshKey,
        triggerRefresh,
      }}
    >
      {children}
    </FilterContext.Provider>
  );
}

export function useFilters() {
  const ctx = useContext(FilterContext);
  if (!ctx) throw new Error('useFilters must be used within FilterProvider');
  return ctx;
}
