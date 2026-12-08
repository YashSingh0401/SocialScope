import React from 'react';
import {
  IconAlert,
  IconAudience,
  IconCompare,
  IconDatabase,
  IconNetwork,
  IconOverview,
  IconPlatformBadge,
  IconReport,
  IconTag,
  IconTimeline,
  IconTrend,
} from './Icons';

export default function Sidebar({
  currentRoute,
  onNavigate,
  alertsCount = null,
  spikesCount = null,
  workspaceName = 'Default Workspace',
  userEmail = null,
  userRole = null,
  onSwitchWorkspace,
  onSignOut,
}) {
  const coreItems = [
    { id: '/overview', label: 'Overview', icon: <IconOverview /> },
    {
      id: '/trends',
      label: 'Trend Radar',
      icon: <IconTrend />,
      badge: typeof spikesCount === 'number' && spikesCount > 0 ? `${spikesCount}` : null,
      badgeClass: 'spike',
    },
    { id: '/topics', label: 'Topics', icon: <IconTag /> },
    { id: '/narratives', label: 'Narratives', icon: <IconTimeline /> },
    { id: '/audience', label: 'Audience', icon: <IconAudience /> },
    { id: '/network', label: 'Network', icon: <IconNetwork /> },
  ];

  const platformItems = [
    { id: '/platforms/reddit', label: 'Reddit', code: 'reddit' },
    { id: '/platforms/youtube', label: 'YouTube', code: 'youtube' },
    { id: '/platforms/telegram', label: 'Telegram', code: 'telegram' },
    { id: '/platforms/x', label: 'X (Twitter)', code: 'x' },
    { id: '/platforms/instagram', label: 'Instagram', code: 'instagram' },
    { id: '/platforms/facebook', label: 'Facebook', code: 'facebook' },
  ];

  const workflowItems = [
    { id: '/compare', label: 'Compare platforms', icon: <IconCompare /> },
    {
      id: '/alerts',
      label: 'Alerts',
      icon: <IconAlert />,
      badge: typeof alertsCount === 'number' && alertsCount > 0 ? `${alertsCount}` : null,
      badgeClass: 'alert',
    },
    { id: '/reports', label: 'Reports', icon: <IconReport /> },
    { id: '/sources', label: 'Sources & Jobs', icon: <IconDatabase /> },
  ];

  const isCurrent = (route) => {
    if (route === '/alerts' && currentRoute.startsWith('/investigations')) return true;
    return currentRoute === route;
  };

  return (
    <aside className="sidebar" aria-label="Main Navigation" role="navigation">
      <div className="sidebar-header">
        <div className="brand-row">
          <div className="brand-mark">S</div>
          <div>
            <div className="brand-name" aria-label="SocialScope homepage">SocialScope</div>
            <div className="brand-badge">{workspaceName}</div>
          </div>
        </div>
      </div>

      <nav className="sidebar-nav" aria-label="Navigation menu">
        <div className="nav-group">
          <div className="nav-group-title">Analytics</div>
          {coreItems.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-item ${isCurrent(item.id) ? 'active' : ''}`}
              onClick={() => onNavigate(item.id)}
              aria-current={isCurrent(item.id) ? 'page' : undefined}
              aria-label={`${item.label} navigation item`}
            >
              <div className="nav-item-content">
                <span className="nav-icon">{item.icon}</span>
                <span>{item.label}</span>
              </div>
              {item.badge && (
                <span className={`nav-count-badge ${item.badgeClass || ''}`}>{item.badge}</span>
              )}
            </button>
          ))}
        </div>

        <div className="nav-group">
          <div className="nav-group-title">Platforms</div>
          {platformItems.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-item ${isCurrent(item.id) ? 'active' : ''}`}
              onClick={() => onNavigate(item.id)}
              aria-current={isCurrent(item.id) ? 'page' : undefined}
              aria-label={`Go to ${item.label}`}
            >
              <div className="nav-item-content">
                <IconPlatformBadge code={item.code} />
                <span>{item.label}</span>
              </div>
            </button>
          ))}
        </div>

        <div className="nav-group">
          <div className="nav-group-title">Operations</div>
          {workflowItems.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-item ${isCurrent(item.id) ? 'active' : ''}`}
              onClick={() => onNavigate(item.id)}
              aria-current={isCurrent(item.id) ? 'page' : undefined}
              aria-label={`${item.label} operations item`}
            >
              <div className="nav-item-content">
                <span className="nav-icon">{item.icon}</span>
                <span>{item.label}</span>
              </div>
              {item.badge && (
                <span className={`nav-count-badge ${item.badgeClass || ''}`}>{item.badge}</span>
              )}
            </button>
          ))}
        </div>
      </nav>

      <div className="sidebar-footer">
        {userEmail ? (
          <div className="sidebar-session">
            <div className="sidebar-user-email" title={userEmail} aria-label="User email: {userEmail}">{userEmail}</div>
            <div className="sidebar-user-meta">
              <span className="role-tag" aria-hidden="true">{userRole || 'member'}</span>
              <div className="sidebar-session-actions">
                {onSwitchWorkspace && (
                  <button type="button" className="btn-link" onClick={onSwitchWorkspace} aria-label="Switch workspace">
                    Switch
                  </button>
                )}
                {onSignOut && (
                  <button type="button" className="btn-link" onClick={onSignOut} aria-label="Sign out">
                    Sign out
                  </button>
                )}
              </div>
            </div>
          </div>
        ) : (
          <div style={{ color: 'var(--color-text-muted)', fontSize: '11.5px' }} aria-label="Local session, no authenticated user">
            Local session
          </div>
        )}
      </div>
    </aside>
  );
}
