const TOKEN_STORAGE_KEY = 'socialscope_session_token';

export function getStoredToken() {
  try {
    // Use sessionStorage as a more secure fallback than localStorage.
    // sessionStorage is cleared on tab/window close, reducing the window
    // of opportunity for token theft via XSS. In production, prefer
    // httpOnly cookies set by the backend, with this as client-side fallback.
    return sessionStorage.getItem(TOKEN_STORAGE_KEY) || '';
  } catch {
    return '';
  }
}

export function setStoredToken(token) {
  try {
    if (token) sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
    else sessionStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // ignore storage restriction
  }
}

export class ApiError extends Error {
  constructor(message, status, requestId = null) {
    super(message);
    this.status = status;
    this.requestId = requestId;
  }
}

export async function request(path, options = {}) {
  const token = getStoredToken();
  const headers = {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {}),
  };

  const config = {
    ...options,
    headers,
  };
  if (options.body && typeof options.body !== 'string') {
    config.body = JSON.stringify(options.body);
  }

  const res = await fetch(path, config);
  const contentType = res.headers.get('content-type') || '';

  let data = null;
  if (contentType.includes('application/json')) {
    try {
      data = await res.json();
    } catch {
      throw new ApiError('Invalid JSON response from backend', res.status);
    }
  } else {
    const text = await res.text();
    if (!res.ok) throw new ApiError(text || `HTTP ${res.status}`, res.status);
    return text;
  }

  if (!res.ok) {
    const msg =
      typeof data?.detail === 'string'
        ? data.detail
        : JSON.stringify(data?.detail || data || `Request failed (${res.status})`);
    throw new ApiError(msg, res.status, data?.request_id || res.headers.get('X-Request-ID'));
  }
  return data;
}

export const api = {
  // Auth & Workspace Shell
  login: (email, password) =>
    request('/v1/auth/session', { method: 'POST', body: { email, password } }),
  register: (email, display_name, password) =>
    request('/v1/auth/register', { method: 'POST', body: { email, display_name, password } }),
  logout: () => request('/v1/auth/session', { method: 'DELETE' }),
  me: () => request('/v1/auth/me'),
  listWorkspaces: () => request('/v1/workspaces'),
  createWorkspace: (name, workspace_id = null) =>
    request('/v1/workspaces', { method: 'POST', body: { name, ...(workspace_id ? { workspace_id } : {}) } }),
  acceptInvite: (token) => request(`/v1/invites/${encodeURIComponent(token)}/accept`, { method: 'POST' }),

  // Scoped v1 Dataset & Jobs
  v1ListDatasets: (wid, signal) => request(`/v1/workspaces/${encodeURIComponent(wid)}/datasets`, { signal }),
  v1CreateDataset: (wid, payload) =>
    request(`/v1/workspaces/${encodeURIComponent(wid)}/datasets`, { method: 'POST', body: payload }),
  v1ImportVersion: (wid, dsId, payload, idempotencyKey) =>
    request(`/v1/workspaces/${encodeURIComponent(wid)}/datasets/${encodeURIComponent(dsId)}/versions/imports`, {
      method: 'POST',
      headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : {},
      body: payload,
    }),
  v1GetJob: (wid, jobId) =>
    request(`/v1/workspaces/${encodeURIComponent(wid)}/jobs/${encodeURIComponent(jobId)}`),

  // Scoped v1 Read APIs
  v1GetOverview: (wid, query = '', signal) =>
    request(`/v1/workspaces/${encodeURIComponent(wid)}/analytics/overview${query ? '?' + query : ''}`, { signal }),
  v1GetTopics: (wid, query = '', signal) =>
    request(`/v1/workspaces/${encodeURIComponent(wid)}/topics${query ? '?' + query : ''}`, { signal }),
  v1GetTrends: (wid, query = '', signal) =>
    request(`/v1/workspaces/${encodeURIComponent(wid)}/trends${query ? '?' + query : ''}`, { signal }),
  v1GetNetwork: (wid, query = '', signal) =>
    request(`/v1/workspaces/${encodeURIComponent(wid)}/network${query ? '?' + query : ''}`, { signal }),
  v1GetAlerts: (wid, query = '', signal) =>
    request(`/v1/workspaces/${encodeURIComponent(wid)}/alerts${query ? '?' + query : ''}`, { signal }),
  v1GetEvidence: (wid, query = '', signal) =>
    request(`/v1/workspaces/${encodeURIComponent(wid)}/evidence${query ? '?' + query : ''}`, { signal }),
  v1GetPlatform: (wid, platform, query = '', signal) =>
    request(`/v1/workspaces/${encodeURIComponent(wid)}/analytics/platforms/${encodeURIComponent(platform)}${query ? '?' + query : ''}`, { signal }),

  // Scoped v1 Investigations & Exports
  v1ListInvestigations: (wid) => request(`/v1/workspaces/${encodeURIComponent(wid)}/investigations`),
  v1GetInvestigation: (wid, id) =>
    request(`/v1/workspaces/${encodeURIComponent(wid)}/investigations/${encodeURIComponent(id)}`),
  v1CreateInvestigation: (wid, payload) =>
    request(`/v1/workspaces/${encodeURIComponent(wid)}/investigations`, { method: 'POST', body: payload }),
  v1RecordDecision: (wid, id, payload) =>
    request(`/v1/workspaces/${encodeURIComponent(wid)}/investigations/${encodeURIComponent(id)}/decisions`, {
      method: 'POST',
      body: payload,
    }),
  v1CreateReport: (wid, payload) =>
    request(`/v1/workspaces/${encodeURIComponent(wid)}/reports`, { method: 'POST', body: payload }),
  v1DownloadReport: (downloadUrl) => request(downloadUrl),

  // Legacy / Operations helpers
  getSources: () => request('/analytics/sources'),
  getReplays: () => request('/replays'),
  createReplay: (payload) => request('/replays', { method: 'POST', body: payload }),
  controlReplay: (id, action) => request(`/replays/${id}/${action}`, { method: 'POST' }),
  getAudience: () => request('/analytics/audience'),
  getNarrative: (limit = 300) => request(`/analytics/narrative?limit=${limit}`),
  getCompare: (platforms = 'reddit,youtube,telegram,x,instagram,facebook') =>
    request(`/analytics/compare?platforms=${encodeURIComponent(platforms)}`),
};
