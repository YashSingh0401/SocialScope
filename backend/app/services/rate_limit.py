"""Sliding-window rate limiter for workspace quota enforcement (HTTP 429)."""

import os
import threading
import time
from collections import deque


class WorkspaceRateLimiter:
    """Thread-safe in-process sliding window rate limiter keyed by workspace/actor."""

    def __init__(self, max_requests: int | None = None, window_seconds: int = 60):
        self.default_limit = max_requests or int(os.environ.get("RATE_LIMIT_PER_MIN", "240"))
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str, limit: int | None = None) -> tuple[bool, int]:
        """Returns (allowed, retry_after_seconds)."""
        effective_limit = limit or self.default_limit
        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            q = self._buckets.setdefault(key, deque())
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= effective_limit:
                oldest = q[0]
                retry_after = max(1, int(self.window_seconds - (now - oldest)) + 1)
                return False, retry_after
            q.append(now)
            return True, 0

    def reset(self):
        with self._lock:
            self._buckets.clear()


rate_limiter = WorkspaceRateLimiter()
