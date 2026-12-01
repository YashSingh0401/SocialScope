"""Short-lived transactional database connections; no credentials in source."""
import os
import socket
from pathlib import Path
from urllib.parse import urlparse

import httpx
import psycopg
from psycopg.rows import dict_row

_DOH_CACHE: dict[str, str] = {}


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


_load_env_fallback()


def connect():
    _load_env_fallback()
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not configured")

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

    # connect_timeout=10 ensures smooth cold-start connection for serverless DBs like Neon
    return psycopg.connect(url, **kwargs)
