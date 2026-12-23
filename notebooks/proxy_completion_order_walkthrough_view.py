"""AP713 presentation adapter: real in-process proxy, synthetic clients only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing, contextmanager
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import socket
import sqlite3
from tempfile import TemporaryDirectory
from threading import Event, Lock
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pandas as pd
from fastapi.testclient import TestClient

from proxy.app import create_app
from proxy.pipeline import ProxyPipeline, question_sha256
from proxy.store import RequestStore
from src.chains import chain

TIERS = ("local", "flash", "pro")
QUESTIONS = tuple(f"AP713-Q{i}: synthetic independent question {i}" for i in range(6))
ORDER = (5, 3, 1, 4, 2, 0)
MODES = ("full", "full", "full", "hint", "hint", "full")
FIXTURE_SHA256 = sha256(json.dumps([QUESTIONS, ORDER, MODES]).encode()).hexdigest()


def denied(*args, **kwargs):
    raise AssertionError("AP713: live network/model/cache forbidden")


@contextmanager
def offline_only():
    """Keep Unix sockets needed by TestClient, deny Internet and default inference."""
    real_socket = socket.socket

    class OfflineSocket(real_socket):
        def __init__(self, family=socket.AF_INET, *args, **kwargs):
            if family in (socket.AF_INET, socket.AF_INET6):
                denied()
            super().__init__(family, *args, **kwargs)

    with ExitStack() as stack:
        for obj, name, replacement in (
            (socket, "socket", OfflineSocket), (socket, "getaddrinfo", denied),
            (socket, "create_connection", denied),
            (httpx.HTTPTransport, "handle_request", denied),
            (httpx.AsyncHTTPTransport, "handle_async_request", denied),
            (chain, "_default_client_factory", denied),
        ):
            stack.enter_context(patch.object(obj, name, replacement))
        yield


def index_of(prompt):
    markers = set(re.findall(r"AP713-Q(\d):", prompt))
    assert len(markers) == 1
    return int(markers.pop())


class StatelessRouter:
    def route(self, questions, threshold):
        assert len(questions) == 1 and threshold == .5
        return [index_of(questions[0]) % 3]


def snapshot(path):
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute("SELECT * FROM requests ORDER BY id")]


def run_walkthrough(*, fail_after_entry=False):
    """Observed submission/completion ledgers; finally releases every finite waiter.

    Persist rank is SQLite's committed row id, NOT a fabricated timestamp or
    completion-list position. HTTP UUID is not stored by production: the bridge
    is the unique synthetic question hash, verified one-to-one before merging.
    """
    entered = [Event() for _ in QUESTIONS]
    release = [Event() for _ in QUESTIONS]
    lock = Lock()
    submitted, completed, generated = [], [], []
    bodies, checkpoints = {}, []

    def generate(tier, prompt):
        i = index_of(prompt)
        assert tier == TIERS[i % 3]
        entered[i].set()
        assert release[i].wait(10), f"release timeout: {i}"
        with lock:
            generated.append(i)
        return dict(text=f"synthetic-answer-{i}", error=None,
                    input_tokens=None if i == 4 else 10 + i,
                    output_tokens=20 + i, thinking_tokens=0,
                    cost_usd=None if i == 3 else (i + 1) / 1000,
                    latency_s=None)

    with offline_only(), TemporaryDirectory(prefix="ap713-") as directory:
        path = Path(directory) / "telemetry.sqlite3"
        with RequestStore(path) as store:
            pipeline = ProxyPipeline(router=StatelessRouter(), store=store,
                                     client_factory=lambda tier: SimpleNamespace(
                                         generate=lambda prompt: generate(tier, prompt)),
                                     enable_cache=False, pro_chain_config="C1")
            with ExitStack() as guards:
                for cache in pipeline._caches.values():
                    guards.enter_context(patch.object(cache, "get", denied))
                    guards.enter_context(patch.object(cache, "put", denied))
                with TestClient(create_app(pipeline=pipeline)) as http:
                    def request(i):
                        with lock:
                            submitted.append(i)
                        response = http.post("/v1/chat/completions", json={
                            "model": "auto", "mode": MODES[i],
                            "messages": [{"role": "user", "content": QUESTIONS[i]}]})
                        response.raise_for_status()
                        with lock:
                            completed.append(i)
                        return response.json()

                    with ThreadPoolExecutor(max_workers=6, thread_name_prefix="AP713") as pool:
                        futures = {}
                        try:
                            for i in range(6):
                                futures[i] = pool.submit(request, i)
                                assert entered[i].wait(10), f"entry timeout: {i}"
                            assert not completed and not snapshot(path)
                            assert http.get("/stats").json()["total_requests"] == 0
                            if fail_after_entry:
                                raise AssertionError("injected failure after all entries")
                            for i in ORDER:
                                release[i].set()
                                bodies[i] = futures[i].result(timeout=15)
                                rows = snapshot(path)
                                checkpoints.append({"completed_question": QUESTIONS[i],
                                                    "successful_responses": len(bodies),
                                                    "SQLite_rows": len(rows),
                                                    "stats_requests": http.get("/stats").json()["total_requests"]})
                        finally:
                            for event in release:
                                event.set()
                    rows = snapshot(path)
                    stats = http.get("/stats").json()
                    assert http.get("/stats").json() == stats

    assert submitted == list(range(6))
    assert completed == generated == list(ORDER)
    assert len(rows) == len(bodies) == stats["total_requests"] == 6
    assert stats["tier_counts"] == dict.fromkeys(TIERS, 2)
    assert stats["cache_hits"] == stats["cache_hit_rate"] == 0
    assert stats["unknown_cost_requests"] == 1
    assert math.isclose(stats["known_cost_usd"], .017)
    assert stats["total_cost_usd"] is None
    assert stats["estimated_savings_vs_always_pro_usd"] is None
    persisted = pd.DataFrame(rows).rename(columns={"id": "persist_rank"})
    assert persisted.question_hash.is_unique
    observed = []
    for i, body in bodies.items():
        observed.append(dict(question_id=f"Q{i}", question=QUESTIONS[i],
                             question_hash=question_sha256(QUESTIONS[i]),
                             http_id=body["id"], submit_rank=submitted.index(i) + 1,
                             complete_rank=completed.index(i) + 1,
                             answer=body["choices"][0]["message"]["content"],
                             response_tier=body["model"],
                             response_mode=body["x_router"]["mode"],
                             response_cost=body["x_router"]["cost_usd"],
                             response_input=body["usage"]["prompt_tokens"],
                             response_output=body["usage"]["completion_tokens"]))
    ledger = pd.DataFrame(observed).merge(persisted, on="question_hash", validate="one_to_one")
    assert ledger.http_id.is_unique
    for row in ledger.to_dict("records"):
        i = int(row["question_id"][1:])
        assert row["answer"] == f"synthetic-answer-{i}"
        assert row["response_tier"] == row["tier"] == TIERS[i % 3]
        assert row["response_mode"] == row["mode"] == MODES[i]
        assert row["cached"] == 0 and row["error"] is None
        for response, stored in (("response_cost", "cost"), ("response_input", "tokens_in"),
                                 ("response_output", "tokens_out")):
            assert (pd.isna(row[response]) and pd.isna(row[stored])) or row[response] == row[stored]
        assert (pd.isna(row["cost"]) if i == 3 else math.isclose(row["cost"], (i + 1) / 1000))
        assert (pd.isna(row["tokens_in"]) if i == 4 else row["tokens_in"] == 10 + i)
        assert row["tokens_out"] == 20 + i
    ledger = ledger.sort_values("submit_rank").reset_index(drop=True)
    for checkpoint in checkpoints:
        assert checkpoint["successful_responses"] == checkpoint["SQLite_rows"] == checkpoint["stats_requests"]
    return {"ledger": ledger, "checkpoints": pd.DataFrame(checkpoints), "stats": stats}


def rendered_tables(result):
    ledger = result["ledger"][["question_id", "submit_rank", "complete_rank", "persist_rank",
                                "http_id", "answer", "tier", "mode", "cost", "tokens_in", "tokens_out"]]
    stats = result["stats"]
    coverage = pd.DataFrame([
        {"metric": "cost (USD)", "known_requests": 5, "denominator_requests": 6,
         "known_subtotal": stats["known_cost_usd"], "complete_total": stats["total_cost_usd"]},
        {"metric": "input (tokens)", "known_requests": 5, "denominator_requests": 6,
         "known_subtotal": result["ledger"].tokens_in.sum(), "complete_total": None},
        {"metric": "output (tokens)", "known_requests": 6, "denominator_requests": 6,
         "known_subtotal": result["ledger"].tokens_out.sum(), "complete_total": result["ledger"].tokens_out.sum()},
    ])
    # Object columns can render None literally despite to_html's na_rep.
    # Normalize missing display values without changing the source frames/stats.
    return {name: frame.astype(object).where(frame.notna(), "unknown").to_html(
                index=False, table_id=name, na_rep="unknown", float_format=lambda v: f"{v:.6g}")
            for name, frame in (("identity-ledger", ledger), ("checkpoints", result["checkpoints"]),
                                ("coverage", coverage), ("stats", pd.DataFrame([stats])))}
