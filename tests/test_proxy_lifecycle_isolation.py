"""App factory ownership and lazy initialization, without model or network I/O."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event, Lock
from types import SimpleNamespace
import socket
import sys

import httpx
import pytest
from fastapi.testclient import TestClient

from proxy.app import create_app
from proxy.store import RequestStore

CHAT = "/v1/chat/completions"
PAYLOAD = {"messages": [{"role": "user", "content": "Synthetic question"}]}


class FakeStore:
    def __init__(self, path=":memory:"):
        assert path == ":memory:"
        self.rows = []
        self.closed = False
        self.close_calls = 0
        self.lock = Lock()

    def close(self):
        assert not self.closed, "Store closed more than once"
        self.close_calls += 1
        self.closed = True

    def log_request(self, **row):
        with self.lock:
            assert not self.closed, "Closed store reused"
            self.rows.append(row)

    def get_stats(self, *, always_pro_cost_per_req=None):
        with self.lock:
            assert not self.closed, "Closed store reused"
            return {
                "total_requests": len(self.rows),
                "tier_counts": {
                    tier: sum(row["tier"] == tier for row in self.rows)
                    for tier in ("local", "flash", "pro")
                },
            }


class FakePipeline:
    def __init__(self, *, store):
        self.store = store
        self.questions = []

    def answer(self, question, *, mode, force_tier):
        self.questions.append(question)
        tier = force_tier or "local"
        self.store.log_request(
            question_hash="synthetic", tier=tier, cached=False,
            tokens_in=None, tokens_out=None, cost=None,
            latency_ms=None, router_ms=None, mode=mode,
        )
        return {"tier": tier, "answer": "Offline answer", "mode": mode}


@pytest.fixture(autouse=True)
def offline_guard(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network/default model clients forbidden in lifecycle tests")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", forbidden)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", forbidden)
    from src.chains import chain

    monkeypatch.setattr(chain, "_default_client_factory", forbidden)
    # Replace the lazy import targets, not app internals or its initialization lock.
    monkeypatch.setitem(sys.modules, "proxy.pipeline", SimpleNamespace(ProxyPipeline=forbidden))
    monkeypatch.setitem(sys.modules, "proxy.store", SimpleNamespace(RequestStore=forbidden))


def install_factories(monkeypatch, *, on_store=None):
    stores, pipelines = [], []

    def make_store(path):
        store = FakeStore(path)
        stores.append(store)
        if on_store is not None:
            on_store()
        return store

    def make_pipeline(*, store):
        pipeline = FakePipeline(store=store)
        pipelines.append(pipeline)
        return pipeline

    monkeypatch.setitem(sys.modules, "proxy.store", SimpleNamespace(RequestStore=make_store))
    monkeypatch.setitem(sys.modules, "proxy.pipeline", SimpleNamespace(ProxyPipeline=make_pipeline))
    return stores, pipelines


def post(client, **fields):
    response = client.post(CHAT, json={**PAYLOAD, **fields})
    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "Offline answer"
    return response


def test_unused_app_health_stats_never_initialize_even_across_lifespans():
    # Both lazy constructors and the default model factory fail if invoked.
    api = create_app()
    for _ in range(2):
        with TestClient(api) as client:
            for _ in range(2):
                health = client.get("/health")
                stats = client.get("/stats")
                assert health.status_code == stats.status_code == 200
                assert health.json() == {
                    "status": "ok", "pipeline_configured": False,
                    "store_configured": False,
                }
                assert stats.json()["total_requests"] == 0
                assert stats.json()["total_cost_usd"] is None


def test_injected_apps_keep_interleaved_stats_and_pipeline_state_separate():
    stores = [FakeStore(), FakeStore()]
    pipelines = [FakePipeline(store=store) for store in stores]
    apps = [create_app(pipeline=pipeline) for pipeline in pipelines]
    with TestClient(apps[0]) as left, TestClient(apps[1]) as right:
        for client, tier, counts in (
            (left, "local", (1, 0)), (right, "pro", (1, 1)),
            (left, "flash", (2, 1)), (right, "pro", (2, 2)),
            (left, "local", (3, 2)),
        ):
            post(client, model=tier)
            assert tuple(c.get("/stats").json()["total_requests"] for c in (left, right)) == counts
        assert left.get("/stats").json()["tier_counts"] == {"local": 2, "flash": 1, "pro": 0}
        assert right.get("/stats").json()["tier_counts"] == {"local": 0, "flash": 0, "pro": 2}
    assert [len(p.questions) for p in pipelines] == [3, 2]
    assert all(store.close_calls == 0 for store in stores)


@pytest.mark.parametrize("injection", ["store", "pipeline", "both"])
def test_caller_sqlite_store_remains_usable_after_app_exit(monkeypatch, injection):
    _, pipelines = install_factories(monkeypatch)
    with RequestStore(":memory:") as store:
        supplied_pipeline = FakePipeline(store=store)
        kwargs = {}
        if injection in ("store", "both"):
            kwargs["store"] = store
        if injection in ("pipeline", "both"):
            kwargs["pipeline"] = supplied_pipeline
        api = create_app(**kwargs)
        for expected in (1, 2):
            with TestClient(api) as client:
                assert client.get("/stats").json()["total_requests"] == expected - 1
                post(client)
            assert store.get_stats()["total_requests"] == expected
        # An actual SQLite write/read after app shutdown, not just a close spy.
        supplied_pipeline.answer("after shutdown", mode="full", force_tier="flash")
        assert store.get_stats()["total_requests"] == 3
        assert len(pipelines) == (1 if injection == "store" else 0)


def test_lazy_apps_own_distinct_stores_and_shutdown_does_not_affect_other_app(monkeypatch):
    stores, pipelines = install_factories(monkeypatch)
    first, second = create_app(), create_app()
    with TestClient(second) as right:
        with TestClient(first) as left:
            post(left)
            post(right, model="pro")
            post(left, model="flash")
            assert left.get("/stats").json()["total_requests"] == 2
            assert right.get("/stats").json()["total_requests"] == 1
            assert stores[0] is not stores[1]
            assert pipelines[0] is not pipelines[1]
        assert stores[0].closed and not stores[1].closed
        post(right)
        assert right.get("/stats").json()["total_requests"] == 2
    assert [store.close_calls for store in stores] == [1, 1]


def test_reopened_owned_app_initializes_once_per_lifespan_under_concurrent_requests(monkeypatch):
    entered, release = Event(), Event()

    def hold_constructor():
        entered.set()
        assert release.wait(timeout=5), "Constructor was not released"

    stores, pipelines = install_factories(monkeypatch, on_store=hold_constructor)
    api = create_app()
    for generation in range(2):
        entered.clear()
        release.clear()
        with TestClient(api) as client:
            assert client.get("/health").json()["pipeline_configured"] is False
            assert client.get("/health").json()["store_configured"] is False
            assert client.get("/stats").json()["total_requests"] == 0
            start = Barrier(5, timeout=5)

            def request():
                start.wait()
                return post(client)

            with ThreadPoolExecutor(max_workers=4) as executor:
                futures = [executor.submit(request) for _ in range(4)]
                try:
                    start.wait()
                    assert entered.wait(timeout=5), "Lazy constructor never entered"
                finally:
                    release.set()
                for future in futures:
                    future.result(timeout=10)
            assert len(stores) == len(pipelines) == generation + 1
            assert pipelines[-1].store is stores[-1]
            assert len(pipelines[-1].questions) == 4
            assert client.get("/stats").json()["total_requests"] == 4
        assert stores[-1].close_calls == 1
        assert stores[-1].closed
    assert stores[0] is not stores[1]
    assert pipelines[0] is not pipelines[1]


def test_owned_store_is_released_on_exceptional_client_exit(monkeypatch):
    stores, pipelines = install_factories(monkeypatch)
    api = create_app()
    with pytest.raises(RuntimeError, match="synthetic caller failure"):
        with TestClient(api) as client:
            post(client)
            raise RuntimeError("synthetic caller failure")
    assert stores[0].close_calls == 1
    with TestClient(api) as client:
        assert client.get("/stats").json()["total_requests"] == 0
        post(client)
    assert len(stores) == len(pipelines) == 2
    assert [store.close_calls for store in stores] == [1, 1]
