"""AP716: event-based, in-process app ownership walkthrough (no real backend)."""
from collections import Counter
from contextlib import ExitStack, contextmanager
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import socket
import sys
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pandas as pd
from fastapi.testclient import TestClient

from proxy.app import create_app
from src.chains import chain

TIERS = ("local", "flash", "pro")
SCHEDULE = (("A", "local"), ("B", "pro"), ("A", "flash"),
            ("B", "pro"), ("A", "local"))
FIXTURE_SHA256 = sha256(json.dumps(SCHEDULE).encode()).hexdigest()


def denied(*args, **kwargs):
    raise AssertionError("AP716: network/default backend forbidden")


@contextmanager
def offline_only():
    """Unix sockets support TestClient's event loop; Internet sockets are denied."""
    original = socket.socket

    class OfflineSocket(original):
        def __init__(self, family=socket.AF_INET, *args, **kwargs):
            if family in (socket.AF_INET, socket.AF_INET6):
                denied()
            super().__init__(family, *args, **kwargs)

    with ExitStack() as stack:
        for obj, name, value in (
            (socket, "socket", OfflineSocket), (socket, "getaddrinfo", denied),
            (socket, "create_connection", denied),
            (httpx.HTTPTransport, "handle_request", denied),
            (httpx.AsyncHTTPTransport, "handle_async_request", denied),
            (chain, "_default_client_factory", denied),
        ):
            stack.enter_context(patch.object(obj, name, value))
        # App lazy imports cannot reach production SQLite or model constructors.
        stack.enter_context(patch.dict(sys.modules, {
            "proxy.store": SimpleNamespace(RequestStore=denied),
            "proxy.pipeline": SimpleNamespace(ProxyPipeline=denied),
        }))
        yield


def reconcile(ledger, responses, stats, registry):
    """Compare independent fake answer events, HTTP envelopes, stats and identity."""
    assert len(ledger) == len(responses)
    assert len({r["request_id"] for r in ledger}) == len(ledger)
    by_id = {r["request_id"]: r for r in responses}
    for row in ledger:
        response = by_id[row["request_id"]]
        assert row["app_id"] == response["app_id"]
        assert row["tier"] == response["tier"]
        assert row["owner"] == registry[row["app_id"]]
        assert response["answer"] == "synthetic:" + row["request_id"]
    result = []
    for app_id, observed in stats.items():
        own = [r for r in ledger if r["app_id"] == app_id]
        replies = [r for r in responses if r["app_id"] == app_id]
        assert len(own) == len(replies) == observed["total_requests"]
        for tier in TIERS:
            left = sum(r["tier"] == tier for r in own)
            right = sum(r["tier"] == tier for r in replies)
            assert left == right == observed["tier_counts"][tier]
            result.append(dict(app_id=app_id, owner=registry[app_id], tier=tier,
                               ledger_requests=left, response_requests=right,
                               stats_requests=observed["tier_counts"][tier],
                               denominator_requests=len(own)))
    return result


def run_walkthrough():
    events, ledger, responses, health, lifecycle, controls = [], [], [], [], [], []
    stats, registry = {}, {}
    active = {"app_id": None, "phase": "setup"}

    def event(resource, action, app_id, owner):
        events.append(dict(sequence=len(events) + 1, app_id=app_id,
                           owner=owner, resource=resource, action=action,
                           phase=active["phase"]))

    class Store:
        def __init__(self, app_id, owner):
            self.app_id, self.owner = app_id, owner
            self.rows, self.closed = [], False
            event("store", "constructor", app_id, owner)

        def close(self):
            assert not self.closed
            self.closed = True
            event("store", "close", self.app_id, self.owner)

        def get_stats(self, **kwargs):
            assert not self.closed
            counts = Counter(self.rows)
            return dict(total_requests=len(self.rows),
                        tier_counts={tier: counts[tier] for tier in TIERS},
                        total_cost_usd=None, latency_ms_p50=None)

    class Pipeline:
        def __init__(self, *, store):
            self.store = store
            event("pipeline", "constructor", store.app_id, "caller" if
                  active["phase"] == "inject" else "app")

        def close(self):
            # Production create_app does NOT call pipeline.close, even if app-created.
            event("pipeline", "close", self.store.app_id, "caller")

        def answer(self, question, *, mode, force_tier):
            assert not self.store.closed
            tier = force_tier or "local"
            ledger.append(dict(request_id=question, app_id=self.store.app_id,
                               owner=self.store.owner, tier=tier))
            self.store.rows.append(tier)
            return dict(tier=tier, answer="synthetic:" + question, mode=mode)

    def make_store(path):
        assert path == ":memory:"
        return Store(active["app_id"], "app")

    def checkpoint(app_ids, phase):
        active["phase"] = phase
        for app_id in app_ids:
            for resource in ("store", "pipeline"):
                selected = [e for e in events if e["app_id"] == app_id
                            and e["resource"] == resource]
                lifecycle.append(dict(app_id=app_id, phase=phase, resource=resource,
                                      constructors=sum(e["action"] == "constructor" for e in selected),
                                      closes=sum(e["action"] == "close" for e in selected)))

    def probe(client, app_id, phase):
        before = len(events)
        h, s = client.get("/health"), client.get("/stats")
        assert h.status_code == s.status_code == 200
        assert len(events) == before, "health/stats initialized a backend"
        health.append(dict(app_id=app_id, phase=phase, **h.json(),
                           total_requests=s.json()["total_requests"]))
        return s.json()

    def post(client, app_id, request_id, tier):
        active.update(app_id=app_id, phase="request")
        reply = client.post("/v1/chat/completions", json={"model": tier,
                            "messages": [{"role": "user", "content": request_id}]})
        assert reply.status_code == 200
        body = reply.json()
        assert all(v is None for v in body["usage"].values())
        assert body["x_router"]["cost_usd"] is None
        responses.append(dict(request_id=request_id, app_id=app_id,
                              tier=body["x_router"]["tier"],
                              answer=body["choices"][0]["message"]["content"],
                              tokens=body["usage"]["total_tokens"],
                              cost_usd=body["x_router"]["cost_usd"],
                              review_status="not_reviewed"))

    with offline_only(), patch.dict(sys.modules, {
        "proxy.store": SimpleNamespace(RequestStore=make_store),
        "proxy.pipeline": SimpleNamespace(ProxyPipeline=Pipeline),
    }):
        unused = create_app()
        with TestClient(unused) as client:
            probe(client, "unused", "before_request")
        checkpoint(["unused"], "after_exit")
        assert not events
        for scenario in ("injected", "owned"):
            ids = [f"{scenario}-{x}" for x in ("A", "B")]
            apps, supplied = [], []
            for app_id in ids:
                registry[app_id] = "caller" if scenario == "injected" else "app"
                active["phase"] = "inject"
                if scenario == "injected":
                    store = Store(app_id, "caller")
                    supplied.append(store)
                    apps.append(create_app(pipeline=Pipeline(store=store)))
                else:
                    apps.append(create_app())
            checkpoint(ids, "before_lifespan")
            with TestClient(apps[1]) as right:
                with TestClient(apps[0]) as left:
                    for app_id, client in zip(ids, (left, right)):
                        probe(client, app_id, "before_request")
                    checkpoint(ids, "entered_before_request")
                    for i, (letter, tier) in enumerate(SCHEDULE):
                        app_id = f"{scenario}-{letter}"
                        post(left if letter == "A" else right, app_id, f"{scenario}-Q{i}", tier)
                        for j, client in enumerate((left, right)):
                            current = probe(client, ids[j], f"after_request_{i + 1}")
                            assert current["total_requests"] == sum(r["app_id"] == ids[j] for r in responses)
                    stats.update({ids[0]: left.get("/stats").json(), ids[1]: right.get("/stats").json()})
                    checkpoint(ids, "before_exit")
                checkpoint(ids, "after_A_exit")
                probe(right, ids[1], "peer_exited")
                if scenario == "owned":
                    with TestClient(apps[0]) as reopened:
                        # New lifespan has no backend: prior owned state was cleared.
                        probe(reopened, ids[0], "reentered_unused")
                        assert reopened.get("/stats").json()["total_requests"] == 0
            checkpoint(ids, "after_both_exit")
            for store in supplied:
                assert not store.closed  # app lifespan leaves caller-owned store alive
                active["phase"] = "caller_cleanup"
                store.close()
            checkpoint(ids, "after_caller_cleanup")

        # Injecting only a store gives app-created pipeline but caller-owned store.
        active["phase"] = "inject"
        store = Store("store-only", "caller")
        app = create_app(store=store)
        registry["store-only"] = "caller"
        with TestClient(app) as client:
            probe(client, "store-only", "before_request")
            post(client, "store-only", "store-only-Q0", "flash")
            stats["store-only"] = client.get("/stats").json()
        checkpoint(["store-only"], "after_exit")
        assert not store.closed
        active["phase"] = "caller_cleanup"
        store.close()

    counts = reconcile(ledger, responses, stats, registry)
    for column, value in (("app_id", "injected-B"), ("owner", "app")):
        changed = deepcopy(ledger)
        changed[0][column] = value
        try:
            reconcile(changed, responses, stats, registry)
        except AssertionError:
            controls.append(dict(mutation=column, detected=True))
        else:
            raise AssertionError("Negative control was not detected")
    return {"responses": pd.DataFrame(responses), "counts": pd.DataFrame(counts),
            "health": pd.DataFrame(health), "lifecycle": pd.DataFrame(lifecycle),
            "events": pd.DataFrame(events), "controls": pd.DataFrame(controls)}


def source_hashes(root):
    return pd.DataFrame([dict(path=name, sha256=sha256((Path(root) / name).read_bytes()).hexdigest())
                         for name in ("proxy/app.py", "proxy/store.py",
                                      "notebooks/proxy_instance_lifecycle_view.py")])


def render(frame, table_id):
    # Object columns full of None otherwise render literal "None" in pandas.
    visible = frame.astype(object).where(frame.notna(), "unknown")
    return visible.to_html(index=False, table_id=table_id, na_rep="unknown")
