"""AP194: real HTTP -> pipeline -> SQLite accounting with controlled overlap."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import re
import socket
import sqlite3
from threading import Barrier, Event, Lock
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from proxy.app import create_app
from proxy.pipeline import ProxyPipeline, question_sha256
from proxy.store import RequestStore
from src.chains import chain


N = 12
TIERS = ("local", "flash", "pro")
QUESTIONS = tuple(f"AP194-Q{i:02d}: synthetic distinct question {i}" for i in range(N))


def mode_for(i):
    # Pro uses the real one-call C1 full chain; both other tiers cover hint/full.
    return "hint" if i % 3 != 2 and (i // 3) % 2 else "full"


def index_of(text):
    markers = set(re.findall(r"AP194-Q(\d{2}):", text))
    assert len(markers) == 1, "Prompt lost or mixed question identity"
    return int(markers.pop())


def routing_observation(i):
    return dict(input_tokens=i + 1, output_tokens=i + 2,
                thinking_tokens=i + 3, cost_usd=(i + 1) / 10000)


class StatelessRouter:
    def route_with_telemetry(self, questions, threshold):
        assert len(questions) == 1 and threshold == 0.5
        i = index_of(questions[0])
        return [i % 3], [routing_observation(i)]


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("AP194 forbids network and default inference")

    real_socket = socket.socket

    class OfflineSocket(real_socket):
        def __init__(self, family=socket.AF_INET, *args, **kwargs):
            if family in (socket.AF_INET, socket.AF_INET6):
                forbidden()
            super().__init__(family, *args, **kwargs)

    monkeypatch.setattr(socket, "socket", OfflineSocket)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", forbidden)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", forbidden)
    monkeypatch.setattr(chain, "_default_client_factory", forbidden)


class ControlledClients:
    def __init__(self):
        self.entered = [Event() for _ in range(N)]
        self.release = [Event() for _ in range(N)]
        self.barrier = Barrier(N + 1, timeout=15)
        self.lock = Lock()
        self.ledger = []

    def factory(self, tier):
        return SimpleNamespace(generate=lambda prompt: self.generate(tier, prompt))

    def generate(self, tier, prompt):
        i = index_of(prompt)
        assert tier == TIERS[i % 3]
        response = dict(text=f"offline-answer-Q{i:02d}", error=None,
                        input_tokens=100 + i, output_tokens=200 + i,
                        thinking_tokens=300 + i, cost_usd=(i + 1) / 1000,
                        latency_s=None)
        if i == 3:
            response["extra"] = {"usage_missing": True}
        if i == 8:
            response["cost_usd"] = None
        if i == 10:
            response["input_tokens"] = None
        with self.lock:
            self.ledger.append(("entered", i, tier, dict(response)))
        self.entered[i].set()
        self.barrier.wait()
        assert self.release[i].wait(15), f"Question {i} was not released"
        with self.lock:
            self.ledger.append(("returned", i, tier, dict(response)))
        return response


def expected_telemetry(i):
    # Independent arithmetic oracle, not production aggregation helpers.
    return {
        "tokens_in": None if i in (3, 10) else 101 + 2 * i,
        "tokens_out": None if i == 3 else 202 + 2 * i,
        "thinking_tokens": None if i == 3 else 303 + 2 * i,
        "cost": None if i in (3, 8) else (i + 1) * 0.0011,
    }


def percentile(values, fraction):
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


@pytest.mark.parametrize("completion_order", [
    tuple(reversed(range(N))),
    (5, 0, 11, 1, 10, 2, 9, 3, 8, 4, 7, 6),
], ids=["reverse", "zigzag"])
def test_concurrent_http_sqlite_stats_reconcile(tmp_path, completion_order):
    clients = ControlledClients()
    path = tmp_path / "concurrent.sqlite3"
    responses, completed = {}, []
    with RequestStore(path) as store:
        pipeline = ProxyPipeline(router=StatelessRouter(), store=store,
                                 client_factory=clients.factory, enable_cache=False,
                                 pro_chain_config="C1")
        with TestClient(create_app(pipeline=pipeline, always_pro_cost_per_req=1)) as http:
            def request(i):
                response = http.post("/v1/chat/completions", json={
                    "model": "auto", "mode": mode_for(i),
                    "messages": [{"role": "user", "content": QUESTIONS[i]}],
                })
                with clients.lock:
                    completed.append(i)
                return response

            with ThreadPoolExecutor(max_workers=N) as pool:
                futures = {}
                try:
                    # Establish an observed send/entry order before allowing any
                    # response. All 12 requests then overlap at the barrier.
                    for i in range(N):
                        futures[i] = pool.submit(request, i)
                        assert clients.entered[i].wait(15), f"No entry for {i}"
                    clients.barrier.wait()
                    assert not completed
                    assert http.get("/stats").json()["total_requests"] == 0
                    for i in completion_order:
                        clients.release[i].set()
                        responses[i] = futures[i].result(timeout=20)
                finally:
                    clients.barrier.abort()
                    for event in clients.release:
                        event.set()
            assert completed == list(completion_order) != list(range(N))
            entered = [row for row in clients.ledger if row[0] == "entered"]
            returned = [row for row in clients.ledger if row[0] == "returned"]
            assert [row[1] for row in entered] == list(range(N))
            assert [row[1] for row in returned] == list(completion_order)
            assert Counter(row[1] for row in returned) == Counter(range(N))
            assert len(clients.ledger) == 2 * N

            # A separate read-only connection sees committed rows, not private
            # RequestStore internals or a mock of its locking/transaction path.
            with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as db:
                db.row_factory = sqlite3.Row
                rows = [dict(row) for row in db.execute("SELECT * FROM requests ORDER BY id")]
                assert db.execute("SELECT COUNT(DISTINCT question_hash) FROM requests").fetchone()[0] == N
            assert len(rows) == N
            assert [row["question_hash"] for row in rows] == [
                question_sha256(QUESTIONS[i]) for i in completion_order]
            by_hash = {row["question_hash"]: row for row in rows}
            http_ids = set()
            for i in range(N):
                response = responses[i]
                assert response.status_code == 200
                body = response.json()
                http_ids.add(body["id"])
                assert body["choices"][0]["message"]["content"] == f"offline-answer-Q{i:02d}"
                row = by_hash[question_sha256(QUESTIONS[i])]
                expected = expected_telemetry(i)
                assert body["model"] == row["tier"] == TIERS[i % 3]
                meta = body["x_router"]
                assert meta["mode"] == row["mode"] == mode_for(i)
                assert meta["cached"] is False and row["cached"] == 0
                assert meta["requested_model"] == "auto"
                assert meta["route_reason"] == row["route_reason"]
                assert row["error"] is None
                for field, value in expected.items():
                    if value is None:
                        assert row[field] is None
                    else:
                        assert row[field] == pytest.approx(value)
                assert meta["cost_usd"] == row["cost"]
                for public, stored in (("prompt_tokens", "tokens_in"),
                                       ("completion_tokens", "tokens_out")):
                    assert body["usage"][public] == row[stored]
                total = (None if expected["tokens_in"] is None or expected["tokens_out"] is None
                         else expected["tokens_in"] + expected["tokens_out"])
                assert body["usage"]["total_tokens"] == total
                for field in ("latency_ms", "router_ms"):
                    assert meta[field] == row[field] and row[field] >= 0
                assert len(meta["trace"]) == 1
                trace = meta["trace"][0]
                assert trace["tier"] == TIERS[i % 3]
                assert trace["input_tokens"] == (None if i in (3, 10) else 100 + i)
                assert trace["output_tokens"] == (None if i == 3 else 200 + i)
                assert trace["thinking_tokens"] == (None if i == 3 else 300 + i)
                assert trace["cost_usd"] == (None if i in (3, 8) else (i + 1) / 1000)
                # Ledger payload identity and telemetry agree with each trace.
                payload, = [entry[3] for entry in returned if entry[1] == i]
                assert payload["text"] == body["choices"][0]["message"]["content"]
                assert payload["input_tokens"] == (None if i == 10 else 100 + i)
            assert len(http_ids) == N
            assert Counter(row["mode"] for row in rows) == Counter({"full": 8, "hint": 4})
            assert Counter((row["tier"], row["mode"]) for row in rows) == Counter(
                (TIERS[i % 3], mode_for(i)) for i in range(N))
            assert sum(row["tokens_in"] is None for row in rows) == 2
            assert sum(row["tokens_out"] is None for row in rows) == 1
            assert sum(row["thinking_tokens"] is None for row in rows) == 1
            stats_response = http.get("/stats")
            assert stats_response.status_code == 200
            stats = stats_response.json()
            assert stats["total_requests"] == N
            assert stats["tier_counts"] == dict.fromkeys(TIERS, 4)
            assert stats["tier_percentages"] == pytest.approx(dict.fromkeys(TIERS, 100 / 3))
            assert stats["cache_hits"] == 0 and stats["cache_hit_rate"] == 0
            known = sum((i + 1) * 0.0011 for i in range(N) if i not in (3, 8))
            assert sum(row["cost"] for row in rows if row["cost"] is not None) == pytest.approx(known)
            assert stats["known_cost_usd"] == pytest.approx(known)
            assert stats["unknown_cost_requests"] == 2
            assert stats["total_cost_usd"] is None
            assert stats["estimated_savings_vs_always_pro_usd"] is None
            assert stats["estimated_savings_pct"] is None
            for suffix, fraction in (("p50", .50), ("p95", .95)):
                assert stats[f"latency_ms_{suffix}"] == pytest.approx(
                    percentile([row["latency_ms"] for row in rows], fraction))
            assert http.get("/stats").json() == stats
