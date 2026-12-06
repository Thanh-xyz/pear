"""Bounded read-only metadata dispatch, sharing a run's HTTP counter.

No subprocesses, automatic redirects or retries. The exclusive journal records
each reservation before transport; it cannot be reopened to reset spent slots.
This is a per-process interface, not a sandbox or account-wide quota service.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import threading
from urllib.parse import urlsplit

import requests

from src.run_limits import RunLimitExceeded


def metadata_routes(ollama_host="http://localhost:11434"):
    base = ollama_host.rstrip("/")
    address = urlsplit(base)
    if (address.scheme != "http" or address.hostname not in ("localhost", "127.0.0.1", "::1")
            or address.username or address.password or address.path or address.query or address.fragment):
        raise ValueError("Ollama metadata requires an explicit loopback HTTP origin")
    return {
        "ollama_heartbeat": ("HEAD", base + "/"),
        "ollama_ps": ("GET", base + "/api/ps"),
        "ollama_tags": ("GET", base + "/api/tags"),
        "groq_models": ("GET", "https://api.groq.com/openai/v1/models"),
        "gemini_models": ("GET", "https://generativelanguage.googleapis.com/v1beta/models"),
    }


class AuxiliaryHttpClient:
    """Count each HEAD/GET against both auxiliary and shared RunLimits caps.

    Native generation/metadata must use the *same* limits object, or separately
    pinned allocations whose sum fits the packet total. Failed/unknown attempts
    are never refunded. Reuse the instance throughout the invocation.
    """

    def __init__(self, limits, *, max_requests, journal, timeout=15,
                 ollama_host="http://localhost:11434"):
        if type(max_requests) is not int or max_requests < 0:
            raise ValueError("Auxiliary max_requests must be a nonnegative integer")
        if isinstance(timeout, bool) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Auxiliary timeout must be finite and positive")
        self.routes = metadata_routes(ollama_host)
        self.limits, self.max_requests, self.timeout = limits, max_requests, timeout
        self.attempts = 0
        self.stop_reason = None
        self.closed = False
        self._lock = threading.Lock()
        self.journal_path = Path(journal)
        self.journal_path.parent.mkdir(parents=True, exist_ok=True)
        self._journal = self.journal_path.open("x", encoding="utf-8")
        self._session = requests.Session()
        self._session.trust_env = False
        for scheme in ("http://", "https://"):
            self._session.mount(scheme, requests.adapters.HTTPAdapter(max_retries=0))
        try:
            self._event("START", max_auxiliary_requests=max_requests,
                        shared_limits=limits.snapshot())
        except BaseException:
            self.close()
            raise

    def _event(self, event, **fields):
        self._journal.write(json.dumps(dict(event=event, **fields), allow_nan=False) + "\n")
        self._journal.flush()
        os.fsync(self._journal.fileno())

    def _stop(self, reason):
        self.stop_reason = self.stop_reason or reason
        # Match the existing runner's fail-closed stop semantics for the shared run.
        self.limits.stop_reason = self.limits.stop_reason or self.stop_reason

    def request(self, route, *, headers=None, params=None):
        """Send one allowlisted metadata request; never log headers/body/query."""
        with self._lock:
            if self.closed:
                raise RunLimitExceeded("auxiliary_client_closed")
            if route not in self.routes:
                self._stop("auxiliary_route_not_allowed")
                raise ValueError(self.stop_reason)
            if params is not None and (route != "gemini_models" or not isinstance(params, dict)
                    or set(params) - {"pageToken", "pageSize"}):
                self._stop("auxiliary_params_not_allowed")
                raise ValueError(self.stop_reason)
            method, url = self.routes[route]
            try:
                self.limits.check()
                if self.attempts >= self.max_requests:
                    raise RunLimitExceeded("auxiliary_http_limit")
                self.limits.reserve()  # Counts metadata/HEAD, not a generation.
            except RunLimitExceeded as error:
                self._stop(str(error))
                self._event("BLOCKED", route=route, reason=self.stop_reason,
                            auxiliary_attempts=self.attempts)
                raise
            self.attempts += 1
            sequence = self.attempts
            try:
                # Persist the reservation before transport, even if the process dies.
                self._event("DISPATCH", sequence=sequence, route=route, method=method,
                            shared_requests=self.limits.snapshot()["requests"])
                self.limits.check()
                response = self._session.request(
                    method, url, headers=headers, params=params, allow_redirects=False,
                    timeout=min(self.timeout, self.limits.remaining_seconds()))
                self._event("RESPONSE", sequence=sequence, status_code=response.status_code)
                if response.status_code != 200:
                    response.close()
                    self._stop("auxiliary_http_status_" + str(response.status_code))
                    raise requests.HTTPError(self.stop_reason)
                return response
            except BaseException as error:
                self._stop("auxiliary_transport_or_journal_error")
                # Never serialize exception text: it may contain an auth header/key.
                self._event("ERROR", sequence=sequence, error_type=type(error).__name__,
                            reason=self.stop_reason)
                raise

    def ollama_status(self):
        """Explicit replacement for `ollama ps`: HEAD heartbeat + GET /api/ps."""
        self.request("ollama_heartbeat").close()
        return self.request("ollama_ps")

    def snapshot(self):
        with self._lock:
            return dict(auxiliary_attempts=self.attempts, max_auxiliary_requests=self.max_requests,
                        stop_reason=self.stop_reason, shared_limits=self.limits.snapshot(),
                        journal=str(self.journal_path), automatic_retry=False,
                        automatic_redirect=False, subprocess_used=False,
                        scope="one process; exclusive journal, no automatic resume")

    def close(self):
        with self._lock:
            if not self.closed:
                self.closed = True
                self._session.close()
                self._journal.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
