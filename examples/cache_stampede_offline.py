"""Controlled duplicate cache misses through the real pipeline, entirely offline."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
import json
from math import fsum, isfinite
from pathlib import Path
import socket
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier, Event, Lock, local
from types import SimpleNamespace
from unittest.mock import patch

from proxy.pipeline import ProxyPipeline
from proxy.store import RequestStore
from src.cache import SemanticCache

QUESTION = "AP317 synthetic: 12 + 35"


def encoder(text):
    """A constant synthetic vector; this fixture only tests identical questions."""
    return [1.0, 0.0]


class Router:
    def route(self, questions, threshold):
        return [1] * len(questions)  # Existing flash tier; no routing inference.


@contextmanager
def offline_only():
    def denied(*args, **kwargs):
        raise AssertionError("AP317 forbids network/default inference")

    with ExitStack() as stack:
        for name in ("connect", "connect_ex", "sendto", "sendmsg", "bind", "listen"):
            stack.enter_context(patch.object(socket.socket, name, denied))
        for name in ("create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex"):
            stack.enter_context(patch.object(socket, name, denied))
        stack.enter_context(patch("src.chains.chain._default_client_factory", denied))
        stack.enter_context(patch("src.llm_client.get_client", denied))
        yield


class _Clients:
    def __init__(self, count, timeout, concurrent):
        self.context = local()
        self.lock = Lock()
        self.calls = []
        self.barrier = Barrier(count + 1, timeout=timeout) if concurrent else None
        self.release = Event()
        self.timeout = timeout

    def __call__(self, tier):
        if tier != "flash":
            raise AssertionError("Unexpected tier")
        return SimpleNamespace(generate=self.generate)

    def generate(self, prompt):
        request_id = self.context.request_id
        # Distinct declared prices make per-request attribution observable.
        cost = (request_id + 1) / 100
        with self.lock:
            self.calls.append({"request_id": request_id, "cost_usd": cost})
        if self.barrier is not None:
            self.barrier.wait()
            if not self.release.wait(self.timeout):
                raise TimeoutError("Synthetic generator was not released")
        return dict(text="SYNTHETIC answer: 47", error=None,
                    input_tokens=10, output_tokens=4, thinking_tokens=0,
                    cost_usd=cost, latency_s=None)


def _run_schedule(directory, name, count, timeout):
    concurrent = name == "concurrent"
    clients = _Clients(count, timeout, concurrent)
    cache = SemanticCache(encoder=encoder)
    path = directory / f"{name}.sqlite3"
    with RequestStore(path) as store:
        pipeline = ProxyPipeline(router=Router(), cache=cache, store=store,
                                 client_factory=clients, pro_chain_config="C1")

        def request(request_id):
            clients.context.request_id = request_id
            result = pipeline.answer(QUESTION)
            if result["error"] is not None:
                raise AssertionError(result["error"])
            return {"request_id": request_id, "cached": result["cached"],
                    "cost_usd": result["cost_usd"]}

        initial = {"cache_entries": len(cache),
                   "store_requests": store.get_stats()["total_requests"]}
        before_release = None
        if concurrent:
            pool = ThreadPoolExecutor(max_workers=count, thread_name_prefix="AP317")
            futures = []
            try:
                futures = [pool.submit(request, i) for i in range(count)]
                clients.barrier.wait()
                # Every callback has entered, but none can return to cache.put.
                before_release = {"cache_entries": len(cache), "misses": cache.misses,
                                  "generate_calls": len(clients.calls),
                                  "store_requests": store.get_stats()["total_requests"]}
                if before_release != dict(cache_entries=0, misses=count,
                                          generate_calls=count, store_requests=0):
                    raise AssertionError("Did not establish simultaneous cold misses")
                clients.release.set()
                responses = [future.result(timeout=timeout) for future in futures]
            finally:
                clients.release.set()
                clients.barrier.abort()
                for future in futures:
                    future.cancel()
                # All harness-controlled waits are bounded and released above.
                pool.shutdown(wait=True, cancel_futures=True)
        else:
            responses = [request(i) for i in range(count)]

        calls_before_followup = len(clients.calls)
        followup = request(count)
        if not followup["cached"] or len(clients.calls) != calls_before_followup:
            raise AssertionError("Post-fill request must hit without generation")
        responses.append(followup)
        stats = store.get_stats()
        # Independent persisted row observations, not the production stats helper.
        with sqlite3.connect(path) as db:
            persisted = db.execute("SELECT cached, cost FROM requests ORDER BY id").fetchall()
        expected_calls = count if concurrent else 1
        expected_cost = fsum((i + 1) / 100 for i in range(expected_calls))
        expected_hits = 1 if concurrent else count
        if (len(clients.calls) != expected_calls
                or sum(r["cached"] for r in responses) != expected_hits
                or fsum(r["cost_usd"] for r in responses) != expected_cost
                or len(persisted) != count + 1
                or sum(row[0] for row in persisted) != expected_hits
                or fsum(row[1] for row in persisted) != expected_cost
                or stats["total_requests"] != count + 1
                or stats["cache_hits"] != expected_hits
                or stats["total_cost_usd"] != expected_cost
                or stats["cache_hit_rate"] != expected_hits / (count + 1)):
            raise AssertionError("Independent accounting did not reconcile")
        return {"schedule": name, "initial": initial,
                "before_release": before_release, "responses": responses,
                "generate_log": sorted(clients.calls, key=lambda row: row["request_id"]),
                "generate_calls": len(clients.calls),
                "calls_before_followup": calls_before_followup,
                "total_cost_usd": expected_cost, "persisted_requests": len(persisted),
                "persisted_cost_usd": fsum(row[1] for row in persisted),
                "stats": {k: stats[k] for k in ("total_requests", "total_cost_usd",
                          "cache_hits", "cache_hit_rate", "unknown_cost_requests")},
                "final_cache_entries": len(cache)}


def run_replay(*, root=None, request_count=2, timeout=5.0):
    """Fresh private cache/store per schedule AND invocation; leaves no runtime DB."""
    if isinstance(request_count, bool) or not isinstance(request_count, int) or request_count < 2:
        raise ValueError("request_count must be an integer >= 2")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be finite and positive")
    with TemporaryDirectory(prefix="AP317-", dir=root) as directory, offline_only():
        runs = {name: _run_schedule(Path(directory), name, request_count, timeout)
                for name in ("sequential", "concurrent")}
    return {"measurement_kind": "synthetic_concurrency", "request_count": request_count,
            "provider_price_usd": None, "production_latency_ms": None,
            "runs": runs}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    print(json.dumps(run_replay(), indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
