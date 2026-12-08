import React, { useState } from 'react';
import { api, setStoredToken } from '../services/api';
import { IconAlert, IconDatabase, IconNetwork } from './Icons';

export default function AuthShell({
  mode = 'signin', // 'signin' | 'workspaces' | 'invite'
  user = null,
  workspaces = [],
  inviteTokenInitial = '',
  onAuthenticated,
  onSelectWorkspace,
  onSignOut,
}) {
  const [tab, setTab] = useState(mode === 'invite' ? 'invite' : 'signin');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [displayName, setDisplayName] = useState('');
  const [inviteToken, setInviteToken] = useState(inviteTokenInitial);
  const [newWorkspaceName, setNewWorkspaceName] = useState('');
  const [error, setError] = useState('');
  const [statusMsg, setStatusMsg] = useState('');
  const [loading, setLoading] = useState(false);

  const handleLogin = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const res = await api.login(email, password);
      setStoredToken(res.token);
      onAuthenticated(res);
    } catch (err) {
      setError(err.message || 'Invalid email or password.');
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const res = await api.register(email, displayName || email.split('@')[0], password);
      setStoredToken(res.token);
      onAuthenticated(res);
    } catch (err) {
      setError(err.message || 'Could not create account.');
    } finally {
      setLoading(false);
    }
  };

  const handleAcceptInvite = async (e) => {
    e.preventDefault();
    setError('');
    setStatusMsg('');
    setLoading(true);
    try {
      const res = await api.acceptInvite(inviteToken.trim());
      setStatusMsg(`Joined workspace ${res.workspace_id} as ${res.role}.`);
      const me = await api.me();
      onAuthenticated({ user: me.user, workspaces: me.workspaces });
    } catch (err) {
      setError(err.message || 'Could not accept invite token.');
    } finally {
      setLoading(false);
    }
  };

  const handleCreateWorkspace = async (e) => {
    e.preventDefault();
    if (!newWorkspaceName.trim()) return;
    setError('');
    setLoading(true);
    try {
      const ws = await api.createWorkspace(newWorkspaceName.trim());
      onSelectWorkspace(ws.workspace_id);
    } catch (err) {
      setError(err.message || 'Could not create workspace.');
    } finally {
      setLoading(false);
    }
  };

  if (mode === 'workspaces' && user) {
    return (
      <div className="auth-shell-wrapper">
        <section className="auth-shell-card" aria-label="Workspace Selection">
          <div className="brand-row" style={{ marginBottom: '18px' }}>
            <div className="brand-mark">S</div>
            <div>
              <div className="brand-name">Select Workspace</div>
              <div className="brand-badge">{user.email}</div>
            </div>
          </div>

          {error && (
            <div className="state-banner error" style={{ marginBottom: '12px', borderRadius: '4px' }}>
              {error}
            </div>
          )}
          {statusMsg && (
            <div className="state-banner" style={{ background: '#f0fdf4', color: '#166534', marginBottom: '12px', borderRadius: '4px' }}>
              {statusMsg}
            </div>
          )}

          <div style={{ marginBottom: '18px' }}>
            {workspaces.map((ws) => (
              <button
                key={ws.workspace_id}
                type="button"
                className="workspace-option-row"
                onClick={() => onSelectWorkspace(ws.workspace_id)}
              >
                <div>
                  <strong style={{ color: 'var(--color-navy-heading)', display: 'block' }}>{ws.name}</strong>
                  <span style={{ fontSize: '11.5px', fontFamily: 'var(--font-mono)', color: 'var(--color-text-muted)' }}>
                    {ws.workspace_id}
                  </span>
                </div>
                <span className="role-tag">{ws.role}</span>
              </button>
            ))}
          </div>

          <form onSubmit={handleCreateWorkspace} style={{ borderTop: '1px solid var(--color-border)', paddingTop: '14px', marginBottom: '14px' }}>
            <div className="auth-form-field">
              <label htmlFor="new-ws-name">Create new workspace</label>
              <div style={{ display: 'flex', gap: '8px' }}>
                <input
                  id="new-ws-name"
                  className="scope-input"
                  style={{ flex: 1 }}
                  value={newWorkspaceName}
                  onChange={(e) => setNewWorkspaceName(e.target.value)}
                  placeholder="e.g. Regional Ops"
                />
                <button type="submit" className="btn-primary btn-small" disabled={loading}>
                  Create
                </button>
              </div>
            </div>
          </form>

          <form onSubmit={handleAcceptInvite} style={{ borderTop: '1px solid var(--color-border)', paddingTop: '14px' }}>
            <div className="auth-form-field">
              <label htmlFor="accept-invite-input">Accept workspace invite token</label>
              <div style={{ display: 'flex', gap: '8px' }}>
                <input
                  id="accept-invite-input"
                  className="scope-input"
                  style={{ flex: 1 }}
                  value={inviteToken}
                  onChange={(e) => setInviteToken(e.target.value)}
                  placeholder="ss_inv_..."
                />
                <button type="submit" className="btn-secondary btn-small" disabled={loading || !inviteToken.trim()}>
                  Join
                </button>
              </div>
            </div>
          </form>

          <div style={{ marginTop: '14px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span style={{ fontSize: '11.5px', color: 'var(--color-text-muted)' }}>
              {workspaces.length} workspace(s) available
            </span>
            <button type="button" className="btn-link" onClick={onSignOut}>
              Sign out
            </button>
          </div>
        </section>
      </div>
    );
  }

  return (
    <div className="auth-split-layout">
      {/* Left Institutional Brand & System Panel */}
      <aside className="auth-brand-panel" aria-label="Platform Overview">
        <div className="auth-brand-top">
          <div className="brand-row">
            <div className="brand-mark auth-brand-mark">S</div>
            <div>
              <div className="auth-brand-title">SocialScope</div>
              <div className="auth-brand-subtitle">Social Intelligence & Narrative Forensics</div>
            </div>
          </div>

          <h1 className="auth-hero-heading">
            Versioned, evidence-backed intelligence across public social streams.
          </h1>
          <p className="auth-hero-copy">
            Sign in to access workspace-isolated datasets, asynchronous NLP enrichment, network centrality graphs, and auditable case reviews.
          </p>

          <div className="auth-feature-list">
            <div className="auth-feature-item">
              <span className="auth-feature-icon"><IconDatabase /></span>
              <div>
                <strong>Immutable Dataset Versions</strong>
                <span>Isolated per-workspace storage with idempotent ingestion and replayable snapshots.</span>
              </div>
            </div>
            <div className="auth-feature-item">
              <span className="auth-feature-icon"><IconNetwork /></span>
              <div>
                <strong>Graph & Narrative Topology</strong>
                <span>Explicit reply/share links separated from inferred hashtag co-occurrences.</span>
              </div>
            </div>
            <div className="auth-feature-item">
              <span className="auth-feature-icon"><IconAlert /></span>
              <div>
                <strong>Human-in-the-Loop Triage</strong>
                <span>Attention-ranked alerts with optimistic revision control and signed report exports.</span>
              </div>
            </div>
          </div>
        </div>

        <div className="auth-brand-footer">
          <span>Authenticated API v1</span>
          <span>PostgreSQL + FastAPI</span>
        </div>
      </aside>

      {/* Right Sign-In / Registration Surface */}
      <main className="auth-form-panel">
        <div className="auth-form-box">
          <div className="auth-form-header">
            <h2 className="auth-form-title">
              {tab === 'signin' ? 'Sign in to workspace' : 'Create analyst account'}
            </h2>
            <p className="auth-form-desc">
              {tab === 'signin'
                ? 'Enter your credentials to start an authenticated session.'
                : 'Register a new account. You can create a workspace or accept an invite after signing in.'}
            </p>
          </div>

          <div className="auth-tabs" role="tablist" aria-label="Authentication mode">
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'signin'}
              className={`auth-tab-btn ${tab === 'signin' ? 'active' : ''}`}
              onClick={() => { setTab('signin'); setError(''); }}
            >
              Sign in
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'register'}
              className={`auth-tab-btn ${tab === 'register' ? 'active' : ''}`}
              onClick={() => { setTab('register'); setError(''); }}
            >
              Create account
            </button>
          </div>

          {error && (
            <div className="state-banner error" style={{ marginBottom: '16px', borderRadius: '6px', border: '1px solid #fecaca' }} role="alert">
              {error}
            </div>
          )}

          {tab === 'signin' ? (
            <form onSubmit={handleLogin} className="auth-form">
              <div className="auth-form-field">
                <label htmlFor="signin-email">Email address</label>
                <input
                  id="signin-email"
                  type="email"
                  autoComplete="email"
                  className="auth-input"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@organization.com"
                  required
                />
              </div>

              <div className="auth-form-field">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <label htmlFor="signin-password">Password</label>
                  <button
                    type="button"
                    className="btn-link"
                    onClick={() => setShowPassword((v) => !v)}
                  >
                    {showPassword ? 'Hide' : 'Show'}
                  </button>
                </div>
                <input
                  id="signin-password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  className="auth-input"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  required
                />
              </div>

              <button
                type="submit"
                className="btn-primary auth-submit-btn"
                disabled={loading}
              >
                {loading ? 'Verifying session...' : 'Sign in'}
              </button>
            </form>
          ) : (
            <form onSubmit={handleRegister} className="auth-form">
              <div className="auth-form-field">
                <label htmlFor="reg-name">Full name</label>
                <input
                  id="reg-name"
                  type="text"
                  autoComplete="name"
                  className="auth-input"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Analyst name"
                  required
                />
              </div>

              <div className="auth-form-field">
                <label htmlFor="reg-email">Email address</label>
                <input
                  id="reg-email"
                  type="email"
                  autoComplete="email"
                  className="auth-input"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@organization.com"
                  required
                />
              </div>

              <div className="auth-form-field">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <label htmlFor="reg-password">Password (min 6 characters)</label>
                  <button
                    type="button"
                    className="btn-link"
                    onClick={() => setShowPassword((v) => !v)}
                  >
                    {showPassword ? 'Hide' : 'Show'}
                  </button>
                </div>
                <input
                  id="reg-password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="new-password"
                  className="auth-input"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Create a password"
                  minLength={6}
                  required
                />
              </div>

              <button
                type="submit"
                className="btn-primary auth-submit-btn"
                disabled={loading}
              >
                {loading ? 'Creating account...' : 'Create account'}
              </button>
            </form>
          )}
        </div>
      </main>
    </div>
  );
}
