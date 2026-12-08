import React, { useState, useEffect, useRef } from 'react';
import { useFilters } from './context/FilterContext';
import { api, getStoredToken, setStoredToken } from './services/api';
import Sidebar from './components/Sidebar';
import TopScopeBar from './components/TopScopeBar';
import AuthShell from './components/AuthShell';

// Analytical, Operational & Platform Pages
import Overview from './pages/Overview';
import TrendRadar from './pages/TrendRadar';
import TopicExplorer from './pages/TopicExplorer';
import NarrativeTimeline from './pages/NarrativeTimeline';
import Audience from './pages/Audience';
import Network from './pages/Network';
import Alerts from './pages/Alerts';
import Investigation from './pages/Investigation';
import Reports from './pages/Reports';
import SourcesAndReplay from './pages/SourcesAndReplay';
import ComparePlatforms from './pages/ComparePlatforms';
import RedditAnalysis from './pages/RedditAnalysis';
import YouTubeAnalysis from './pages/YouTubeAnalysis';
import TelegramAnalysis from './pages/TelegramAnalysis';
import XAnalysis from './pages/XAnalysis';
import InstagramAnalysis from './pages/InstagramAnalysis';
import FacebookAnalysis from './pages/FacebookAnalysis';

function getRoutePath() {
  const hash = window.location.hash.replace(/^#/, '');
  const path = hash.split('?')[0];
  if (!path || path === '/' || path === '') return '/overview';
  return path;
}

export default function App() {
  const [currentRoute, setCurrentRoute] = useState(getRoutePath());
  const [isConnected, setIsConnected] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [errorNotice, setErrorNotice] = useState('');
  const [accessDenied, setAccessDenied] = useState(false);

  // Auth & Workspace session state
  const [authChecked, setAuthChecked] = useState(false);
  const [user, setUser] = useState(null);
  const [workspaces, setWorkspaces] = useState([]);
  const [showWorkspacePicker, setShowWorkspacePicker] = useState(false);

  // Scoped datasets and live analytics snapshots
  const [datasets, setDatasets] = useState([]);
  const [overviewData, setOverviewData] = useState(null);
  const [trendsData, setTrendsData] = useState(null);
  const [topicsData, setTopicsData] = useState(null);
  const [networkData, setNetworkData] = useState(null);
  const [alertsData, setAlertsData] = useState(null);
  const [evidenceData, setEvidenceData] = useState(null);

  const responseCacheRef = useRef({});

  const {
    workspaceId,
    setWorkspaceId,
    datasetVersion,
    setDatasetVersion,
    queryString,
    cacheKey,
    refreshKey,
    clearPlatformFilters,
    triggerRefresh,
  } = useFilters();

  // Sync browser Back / Forward navigation
  useEffect(() => {
    const onHashChange = () => setCurrentRoute(getRoutePath());
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  // Verify existing session token on startup
  useEffect(() => {
    let active = true;
    async function verifySession() {
      const token = getStoredToken();
      if (!token) {
        if (active) setAuthChecked(true);
        return;
      }
      try {
        const me = await api.me();
        if (active) {
          setUser(me.user);
          setWorkspaces(me.workspaces || []);
          setIsConnected(true);
        }
      } catch {
        setStoredToken('');
        if (active) {
          setUser(null);
          setWorkspaces([]);
        }
      } finally {
        if (active) setAuthChecked(true);
      }
    }
    verifySession();
    return () => { active = false; };
  }, []);

  // Load workspace datasets whenever authenticated workspace changes
  useEffect(() => {
    if (!user || !workspaceId) return;
    const controller = new AbortController();
    api.v1ListDatasets(workspaceId, controller.signal)
      .then((res) => {
        setDatasets(res.items || []);
        setAccessDenied(false);
      })
      .catch((err) => {
        if (err.name === 'AbortError') return;
        if (err.status === 401) {
          setStoredToken('');
          setUser(null);
        } else if (err.status === 403) {
          setAccessDenied(true);
        }
      });
    return () => controller.abort();
  }, [user, workspaceId, refreshKey]);

  // Fetch workspace- and version-scoped analytics (cancel superseded requests)
  useEffect(() => {
    if (!user || !workspaceId || !datasetVersion) return;
    const controller = new AbortController();
    const cached = responseCacheRef.current[cacheKey];
    if (cached) {
      setOverviewData(cached.overview);
      setTrendsData(cached.trends);
      setTopicsData(cached.topics);
      setNetworkData(cached.network);
      setAlertsData(cached.alerts);
      setEvidenceData(cached.evidence);
    }

    async function fetchScopedData() {
      setIsLoading(true);
      setErrorNotice('');
      setAccessDenied(false);
      try {
        const [o, tr, top, net, alt, ev] = await Promise.all([
          api.v1GetOverview(workspaceId, queryString, controller.signal),
          api.v1GetTrends(workspaceId, queryString, controller.signal),
          api.v1GetTopics(workspaceId, queryString, controller.signal),
          api.v1GetNetwork(workspaceId, queryString, controller.signal),
          api.v1GetAlerts(workspaceId, queryString, controller.signal),
          api.v1GetEvidence(workspaceId, `${queryString}&limit=25`, controller.signal),
        ]);

        if (!controller.signal.aborted) {
          setOverviewData(o);
          setTrendsData(tr);
          setTopicsData(top);
          setNetworkData(net);
          setAlertsData(alt);
          setEvidenceData(ev);
          responseCacheRef.current[cacheKey] = {
            overview: o, trends: tr, topics: top, network: net, alerts: alt, evidence: ev,
          };
          setIsConnected(true);
        }
      } catch (err) {
        if (err.name === 'AbortError') return;
        if (err.status === 401) {
          setStoredToken('');
          setUser(null);
          setIsConnected(false);
        } else if (err.status === 403) {
          setAccessDenied(true);
          setIsConnected(true);
        } else {
          setErrorNotice(err.message || 'Failed to refresh scoped analytics.');
          setIsConnected(err.status !== undefined);
        }
      } finally {
        if (!controller.signal.aborted) setIsLoading(false);
      }
    }

    fetchScopedData();
    return () => controller.abort();
  }, [user, workspaceId, datasetVersion, queryString, cacheKey]);

  const navigateTo = (route) => {
    if (route.startsWith('/platforms/') || currentRoute.startsWith('/platforms/')) {
      clearPlatformFilters();
    }
    const qs = window.location.hash.includes('?') ? '?' + window.location.hash.split('?')[1] : '';
    window.location.hash = `${route}${qs}`;
    setCurrentRoute(route);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleSelectAlert = (id) => {
    navigateTo(`/investigations/${encodeURIComponent(id)}`);
  };

  const handleAuthenticated = (authPayload) => {
    setUser(authPayload.user);
    const wsList = authPayload.workspaces || [];
    setWorkspaces(wsList);
    setIsConnected(true);
    if (wsList.length === 1) {
      setWorkspaceId(wsList[0].workspace_id);
      setShowWorkspacePicker(false);
    } else if (!wsList.some((w) => w.workspace_id === workspaceId)) {
      setShowWorkspacePicker(true);
    }
  };

  const handleSignOut = async () => {
    try {
      await api.logout();
    } catch {
      // ignore network error during signout
    }
    setStoredToken('');
    setUser(null);
    setWorkspaces([]);
    setOverviewData(null);
  };

  if (!authChecked) {
    return (
      <div className="auth-shell-wrapper">
        <div className="auth-shell-card">
          <div style={{ color: 'var(--color-text-muted)', fontSize: '13px' }}>
            Verifying session...
          </div>
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <AuthShell
        mode="signin"
        onAuthenticated={handleAuthenticated}
      />
    );
  }

  if (showWorkspacePicker || workspaces.length === 0) {
    return (
      <AuthShell
        mode="workspaces"
        user={user}
        workspaces={workspaces}
        onAuthenticated={handleAuthenticated}
        onSelectWorkspace={(wid) => {
          setWorkspaceId(wid);
          setShowWorkspacePicker(false);
          api.me().then((me) => setWorkspaces(me.workspaces || [])).catch(() => {});
        }}
        onSignOut={handleSignOut}
      />
    );
  }

  const activeWs = workspaces.find((w) => w.workspace_id === workspaceId) || workspaces[0];
  const liveAlertsCount = alertsData?.alerts ? alertsData.alerts.length : null;
  const liveSpikesCount = trendsData?.spike_alerts ? trendsData.spike_alerts.length : null;

  const renderCurrentPage = () => {
    if (accessDenied) {
      return (
        <div className="screen-container">
          <div className="analyst-workstation-card" style={{ padding: '32px' }}>
            <div className="state-banner denied" style={{ borderRadius: '6px' }}>
              <strong>Access denied (403):</strong> Your account ({user.email}) does not have access to workspace <code>{workspaceId}</code>.
            </div>
            <div style={{ marginTop: '16px' }}>
              <button type="button" className="btn-primary" onClick={() => setShowWorkspacePicker(true)}>
                Switch Workspace
              </button>
            </div>
          </div>
        </div>
      );
    }

    if (currentRoute === '/overview') {
      return (
        <Overview
          overview={overviewData}
          trends={trendsData}
          alerts={alertsData}
          evidence={evidenceData}
          datasets={datasets}
          isLoading={isLoading}
          errorNotice={errorNotice}
          onChooseDataset={(ver) => setDatasetVersion(ver)}
          onNavigate={navigateTo}
          onSelectAlert={handleSelectAlert}
        />
      );
    }
    if (currentRoute === '/trends') {
      return <TrendRadar trends={trendsData} topics={topicsData} isLoading={isLoading} errorNotice={errorNotice} onNavigate={navigateTo} />;
    }
    if (currentRoute === '/topics') {
      return <TopicExplorer topics={topicsData} evidence={evidenceData} isLoading={isLoading} errorNotice={errorNotice} onNavigate={navigateTo} />;
    }
    if (currentRoute === '/narratives') {
      return <NarrativeTimeline isLoading={isLoading} onNavigate={navigateTo} />;
    }
    if (currentRoute === '/audience') {
      return <Audience overview={overviewData} isLoading={isLoading} onNavigate={navigateTo} />;
    }
    if (currentRoute === '/network') {
      return <Network networkData={networkData} evidence={evidenceData} isLoading={isLoading} errorNotice={errorNotice} onNavigate={navigateTo} />;
    }
    if (currentRoute === '/alerts') {
      return <Alerts alertsData={alertsData} isLoading={isLoading} errorNotice={errorNotice} onSelectAlert={handleSelectAlert} onNavigate={navigateTo} />;
    }
    if (currentRoute.startsWith('/investigations')) {
      const id = currentRoute.split('/')[2] || '';
      return <Investigation alertId={decodeURIComponent(id)} workspaceId={workspaceId} alertsData={alertsData} evidence={evidenceData} onNavigate={navigateTo} />;
    }
    if (currentRoute === '/reports') {
      return <Reports workspaceId={workspaceId} datasetVersion={datasetVersion} alertsData={alertsData} onNavigate={navigateTo} />;
    }
    if (currentRoute === '/sources') {
      return <SourcesAndReplay workspaceId={workspaceId} datasets={datasets} onRefresh={triggerRefresh} onNavigate={navigateTo} />;
    }
    if (currentRoute === '/compare') {
      return <ComparePlatforms onNavigate={navigateTo} />;
    }
    if (currentRoute === '/platforms/reddit') {
      return <RedditAnalysis workspaceId={workspaceId} queryString={queryString} onNavigate={navigateTo} />;
    }
    if (currentRoute === '/platforms/youtube') {
      return <YouTubeAnalysis workspaceId={workspaceId} queryString={queryString} onNavigate={navigateTo} />;
    }
    if (currentRoute === '/platforms/telegram') {
      return <TelegramAnalysis workspaceId={workspaceId} queryString={queryString} onNavigate={navigateTo} />;
    }
    if (currentRoute === '/platforms/x') {
      return <XAnalysis workspaceId={workspaceId} queryString={queryString} onNavigate={navigateTo} />;
    }
    if (currentRoute === '/platforms/instagram') {
      return <InstagramAnalysis workspaceId={workspaceId} queryString={queryString} onNavigate={navigateTo} />;
    }
    if (currentRoute === '/platforms/facebook') {
      return <FacebookAnalysis workspaceId={workspaceId} queryString={queryString} onNavigate={navigateTo} />;
    }

    return <Overview overview={overviewData} trends={trendsData} alerts={alertsData} evidence={evidenceData} datasets={datasets} isLoading={isLoading} errorNotice={errorNotice} onChooseDataset={(ver) => setDatasetVersion(ver)} onNavigate={navigateTo} onSelectAlert={handleSelectAlert} />;
  };

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>

      <Sidebar
        currentRoute={currentRoute}
        onNavigate={navigateTo}
        alertsCount={liveAlertsCount}
        spikesCount={liveSpikesCount}
        workspaceName={activeWs?.name || workspaceId}
        userEmail={user.email}
        userRole={activeWs?.role}
        onSwitchWorkspace={() => setShowWorkspacePicker(true)}
        onSignOut={handleSignOut}
      />

      <div className="main-wrapper">
        <TopScopeBar
          isConnected={isConnected}
          datasets={datasets}
          onOpenSources={() => navigateTo('/sources')}
          onRefresh={triggerRefresh}
        />

        <main id="main-content" className="main-content" role="main">
          {renderCurrentPage()}
        </main>
      </div>
    </div>
  );
}
