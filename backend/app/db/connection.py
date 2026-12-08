"""Short-lived transactional database connections with lightweight TLS connection reuse; no credentials in source."""
import atexit
import os
import queue
import socket
import threading
from pathlib import Path
from urllib.parse import urlparse

import httpx
import psycopg
from psycopg.pq import TransactionStatus
from psycopg.rows import dict_row

_DOH_CACHE: dict[str, str] = {}
_POOLS: dict[str, queue.LifoQueue] = {}
_POOL_LOCK = threading.Lock()


def _load_env_fallback():
    """Lightweight .env loader if variables are not already present in os.environ."""
    root_env = Path(__file__).resolve().parents[3] / ".env"
    if root_env.exists():
        try:
            for line in root_env.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    k, v = k.strip(), v.strip().strip("'").strip('"')
                    if k and k not in os.environ:
                        os.environ[k] = v
        except Exception:
            pass


def _resolve_hostaddr_fallback(host: str) -> str | None:
    """Resolve A record via DNS-over-HTTPS if local OS DNS refuses/fails."""
    if host in _DOH_CACHE:
        return _DOH_CACHE[host]
    try:
        res = httpx.get(
            "https://dns.google/resolve",
            params={"name": host, "type": "A"},
            timeout=5.0,
        )
        if res.status_code == 200:
            for ans in res.json().get("Answer", []):
                if ans.get("type") == 1 and ans.get("data"):
                    _DOH_CACHE[host] = ans["data"]
                    return ans["data"]
    except Exception:
        pass
    return None


def _open_raw_connection(url: str) -> psycopg.Connection:
    parsed = urlparse(url)
    host = parsed.hostname
    kwargs: dict = {"connect_timeout": 10, "row_factory": dict_row}

    if host:
        if host in _DOH_CACHE:
            kwargs["hostaddr"] = _DOH_CACHE[host]
        else:
            try:
                socket.getaddrinfo(host, parsed.port or 5432)
            except socket.gaierror:
                ip = _resolve_hostaddr_fallback(host)
                if ip:
                    kwargs["hostaddr"] = ip

    return psycopg.connect(url, **kwargs)


def _get_pool(url: str) -> queue.LifoQueue:
    with _POOL_LOCK:
        if url not in _POOLS:
            _POOLS[url] = queue.LifoQueue(maxsize=6)
        return _POOLS[url]


def _close_all_pools():
    with _POOL_LOCK:
        for q in _POOLS.values():
            while True:
                try:
                    c = q.get_nowait()
                    if not c.closed:
                        c.close()
                except queue.Empty:
                    break
                except Exception:
                    break
        _POOLS.clear()


atexit.register(_close_all_pools)


class _PooledConnection:
    """Context manager that commits/rolls back each transaction and returns live connections to the pool."""

    def __init__(self, url: str):
        self._url = url
        self._pool = _get_pool(url)
        self._conn: psycopg.Connection | None = None

    def __enter__(self) -> psycopg.Connection:
        while True:
            try:
                candidate = self._pool.get_nowait()
                if not candidate.closed and not candidate.broken:
                    try:
                        # Lightweight check if socket was closed by serverless proxy
                        if candidate.info.transaction_status == TransactionStatus.IDLE:
                            self._conn = candidate
                            return self._conn
                    except Exception:
                        pass
                try:
                    candidate.close()
                except Exception:
                    pass
            except queue.Empty:
                break

        self._conn = _open_raw_connection(self._url)
        return self._conn

    def __exit__(self, exc_type, exc_val, exc_tb):
        conn = self._conn
        self._conn = None
        if conn is None:
            return False

        try:
            if exc_type is not None:
                if not conn.closed:
                    conn.rollback()
            else:
                if not conn.closed:
                    conn.commit()
        except Exception:
            try:
                conn.close()
            except Exception:
                pass
            return False

        if not conn.closed and not conn.broken:
            try:
                self._pool.put_nowait(conn)
                return False
            except queue.Full:
                pass

        try:
            conn.close()
        except Exception:
            pass
        return False


_load_env_fallback()


def connect():
    _load_env_fallback()
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not configured")
    return _PooledConnection(url)
