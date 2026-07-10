# -*- coding: utf-8 -*-
"""
Shared HTTP client for all LLM API calls.

Fixes recurring `SSL: UNEXPECTED_EOF_WHILE_READING` errors against OpenRouter by:
  1. Reusing a single pooled connection (keep-alive) instead of a fresh TLS
     handshake per call. A burst of concurrent bare requests.post() calls is
     what triggers the mid-read connection resets.
  2. Retrying connect/read failures at the socket layer via urllib3, so a
     transient reset never bubbles up to the application retry loop.

All modules should call get_session() rather than using requests.post directly.
"""
import threading
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

_session = None
_lock = threading.Lock()

# Pool must comfortably cover the executor's concurrency (api_semaphore = 5)
# plus planner/reflector/debater running alongside.
_POOL_SIZE = 20


def get_session() -> requests.Session:
    """Return the process-wide pooled Session, creating it on first use."""
    global _session
    if _session is None:
        with _lock:
            if _session is None:
                _session = _build_session()
    return _session


def _build_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=3,
        connect=3,       # retry failed TLS handshakes
        read=3,          # retry mid-read connection drops (the SSL EOF case)
        status=2,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["POST", "GET"]),
        backoff_factor=1.5,   # 0s, 1.5s, 3s, 6s ... with urllib3 jitter
        respect_retry_after_header=True,
    )
    adapter = HTTPAdapter(
        max_retries=retry,
        pool_connections=_POOL_SIZE,
        pool_maxsize=_POOL_SIZE,
    )
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session
