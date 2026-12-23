"""Fixed synthetic request arrival orders through the real pipeline/cache.

Run: .venv/bin/python -m examples.cache_arrival_order_offline
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
from hashlib import sha256
import json
from math import cos, radians, sin
import socket
from unittest.mock import patch

import pandas as pd

from proxy.pipeline import ProxyPipeline
from src.cache import SemanticCache


THRESHOLD = 0.90  # Fixed demonstration constant, not fitted or recommended.
REQUESTS = (
    {"id": "sum", "question": "Tính tổng 2 và 3", "operation": "add", "gold": "5"},
    {"id": "repeat", "question": "Tính tổng 2 và 3", "operation": "add", "gold": "5"},
    {"id": "paraphrase", "question": "Cộng 2 với 3", "operation": "add", "gold": "5"},
    {"id": "product", "question": "Tính tích 2 và 3", "operation": "multiply", "gold": "6"},
)
ORDERS = {
    "sum_first": ("sum", "repeat", "paraphrase", "product"),
    "bridge_first": ("paraphrase", "sum", "repeat", "product"),
    "product_first": ("product", "paraphrase", "sum", "repeat"),
}
# A bridge is near both endpoints; endpoints are not near each other.
# All questions share the ordered numeric signature (2, 3).
ANGLES = {REQUESTS[0]["question"]: -20, REQUESTS[2]["question"]: 0,
          REQUESTS[3]["question"]: 20}
# Solver response schedule is fixed by exact question, NOT arrival position.
RESPONSES = {"Tính tổng 2 và 3": "5", "Cộng 2 với 3": "5", "Tính tích 2 và 3": "6"}


def encoder(question):
    angle = radians(ANGLES[question])
    return [cos(angle), sin(angle)]


@contextmanager
def offline_only():
    def denied(*args, **kwargs):
        raise AssertionError("AP190 forbids network/default clients")

    with ExitStack() as stack:
        for name in ("connect", "connect_ex", "sendto", "sendmsg", "bind", "listen"):
            stack.enter_context(patch.object(socket.socket, name, denied))
        for name in ("create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex"):
            stack.enter_context(patch.object(socket, name, denied))
        stack.enter_context(patch("src.chains.chain._default_client_factory", denied))
        stack.enter_context(patch("src.llm_client.get_client", denied))
        yield


class ObservedCache(SemanticCache):
    """Record the *single actual* pipeline lookup; delegate all cache behavior.

    No preflight lookup, cache seeding, alternate search or extra put occurs.
    """

    def get(self, question, *, embedding=None):
        self.last_lookup = super().get(question, embedding=embedding)
        return self.last_lookup


class Router:
    def route(self, questions, threshold):
        return [1] * len(questions)


class Clients:
    def __init__(self):
        self.calls = []
        self.request_id = None

    def __call__(self, tier):
        if tier != "flash":
            raise AssertionError("Unexpected tier")
        owner = self

        class Client:
            def generate(self, prompt):
                matches = [q for q in RESPONSES if prompt.endswith(q)]
                if len(matches) != 1:
                    raise AssertionError("Unknown synthetic prompt")
                question, = matches
                answer = RESPONSES[question]
                owner.calls.append({"request_id": owner.request_id, "tier": tier,
                                    "question": question, "answer": answer,
                                    "prompt_sha256": sha256(prompt.encode()).hexdigest()})
                # Real provider price, token usage and latency are unknown.
                return {"text": answer, "error": None}

        return Client()


def run_order(name, *, enable_cache):
    by_id = {r["id"]: r for r in REQUESTS}
    cache = ObservedCache(threshold=THRESHOLD, encoder=encoder, require_same_numbers=True)
    clients = Clients()
    pipeline = ProxyPipeline(router=Router(), cache=cache, client_factory=clients,
                             enable_cache=enable_cache, pro_chain_config="C1")
    inserted_by_question = {}
    rows = []
    for position, request_id in enumerate(ORDERS[name]):
        request = by_id[request_id]
        clients.request_id = request_id
        before = len(clients.calls)
        result = pipeline.answer(request["question"])
        if result["error"] is not None:
            raise AssertionError(result["error"])
        source_id = None
        match_type = None
        entry_correct = None  # No entry was used on misses/disabled-cache requests.
        if result["cached"]:
            lookup = cache.last_lookup
            source_id = inserted_by_question[lookup.entry.question]
            match_type = lookup.match_type
            # Entry identity/equivalence and answer correctness are separate checks.
            entry_correct = by_id[source_id]["operation"] == request["operation"]
        elif enable_cache:
            inserted_by_question[request["question"]] = request_id
        rows.append({"id": request_id, "position": position,
                     "cached": result["cached"], "tier": result["tier"],
                     "answer": result["answer"], "gold": request["gold"],
                     "source_entry_id": source_id, "match_type": match_type,
                     "entry_correct": entry_correct,
                     "answer_correct": result["answer"] == request["gold"],
                     "solver_calls": len(clients.calls) - before})
    hits = sum(r["cached"] for r in rows)
    misses = len(rows) - hits
    assert sum(r["solver_calls"] for r in rows) == len(clients.calls) == misses
    assert all(r["solver_calls"] == (0 if r["cached"] else 1) for r in rows)
    assert cache.hits == hits
    assert cache.misses == (misses if enable_cache else 0)
    return {"order": name, "cache_enabled": enable_cache, "records": rows,
            "summary": {"requests": len(rows), "hits": hits, "misses": misses,
                        "hit_rate": hits / len(rows), "solver_calls": len(clients.calls),
                        "correct_entry_hits": sum(r["entry_correct"] is True for r in rows),
                        "wrong_entry_hits": sum(r["entry_correct"] is False for r in rows),
                        "correct_answers": sum(r["answer_correct"] for r in rows),
                        "cache_lookups": cache.hits + cache.misses,
                        "final_cache_size": len(cache)},
            "call_ledger": clients.calls}


def run_example():
    with offline_only():
        runs = [run_order(name, enable_cache=enabled)
                for enabled in (False, True) for name in ORDERS]
    # Merge by stable ID, never by arrival position. Position remains diagnostic.
    joined = []
    for request in REQUESTS:
        for run in runs:
            row, = [r for r in run["records"] if r["id"] == request["id"]]
            joined.append({"order": run["order"], "cache_enabled": run["cache_enabled"], **row})
    fixture = {"requests": REQUESTS, "orders": ORDERS, "angles": ANGLES,
               "responses": RESPONSES, "threshold": THRESHOLD}
    return {"task_id": "AP190", "synthetic": True, "threshold": THRESHOLD,
            "fixture_sha256": sha256(json.dumps(fixture, sort_keys=True,
                                                ensure_ascii=False).encode()).hexdigest(),
            "provider_price_usd": None, "model_latency_ms": None,
            "token_usage": None, "runs": runs, "joined_by_id": joined}


def main():
    report = run_example()
    print(pd.DataFrame(report["joined_by_id"]).to_string(index=False, na_rep="null"))
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
