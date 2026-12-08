import { useState, useEffect } from 'react';
import { api } from '../services/api';

export function usePlatformData(workspaceId, platform, queryString) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!workspaceId || !queryString) return;
    const controller = new AbortController();
    setLoading(true);
    setError('');
    api.v1GetPlatform(workspaceId, platform, queryString, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) setData(res);
      })
      .catch((err) => {
        if (err.name === 'AbortError') return;
        setError(err.message || `Failed to load ${platform} analytics`);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [workspaceId, platform, queryString]);

  return { data, loading, error };
}
