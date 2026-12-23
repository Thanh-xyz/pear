"""Synthetic cache-lifecycle replay; never invokes the live benchmark runner."""
from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager
from copy import deepcopy
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
import socket
from unittest.mock import patch

from proxy.pipeline import ProxyPipeline
from proxy.store import RequestStore
from src.cache import SemanticCache

FIXTURES = (
    {"id": "a", "question": "12 + 35"},
    {"id": "b", "question": "26 + 41"},
    {"id": "c", "question": "53 + 18"},
)
# Declared before any execution. Warmup IDs refer only to this synthetic fixture.
SCHEDULES = {
    "cold-start": {"warmup_ids": (), "request_ids": ("a", "b", "a", "c", "b")},
    "warm-start": {"warmup_ids": ("a",), "request_ids": ("a", "b", "a", "c", "b")},
}
CONFIGS = {"router_no_cache": False, "router_cache": True}
ORDERS = (tuple(CONFIGS), tuple(reversed(CONFIGS)))


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             allow_nan=False).encode()).hexdigest()


def encoder(text):
    """Deterministic synthetic vector, not a learned semantic encoder."""
    return [float(byte) for byte in sha256(text.encode()).digest()]


@contextmanager
def network_blocked():
    """Fail closed even if an accidental default-client branch is introduced."""
    def denied(*args, **kwargs):
        raise AssertionError("AP140 forbids network/default model clients")

    with ExitStack() as stack:
        for name in ("connect", "connect_ex", "sendto", "sendmsg", "bind", "listen"):
            stack.enter_context(patch.object(socket.socket, name, denied))
        for name in ("create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex"):
            stack.enter_context(patch.object(socket, name, denied))
        stack.enter_context(patch("src.chains.chain._default_client_factory", denied))
        stack.enter_context(patch("src.llm_client.get_client", denied))
        yield


class Router:
    def route(self, questions, threshold):
        return [1] * len(questions)


class Clients:
    def __init__(self, cost):
        self.calls = []
        self.cost = cost

    def __call__(self, tier):
        if tier != "flash":
            raise AssertionError("Unexpected synthetic tier")
        owner = self

        class Client:
            def generate(self, prompt):
                owner.calls.append({"tier": tier, "prompt_sha256": sha256(prompt.encode()).hexdigest()})
                return {"text": "SYNTHETIC replay response", "error": None,
                        "input_tokens": 10, "output_tokens": 4, "thinking_tokens": 0,
                        "cost_usd": owner.cost, "latency_s": 0.001}

        return Client()


def summarize(rows):
    costs = [r["fake_cost_usd"] for r in rows]
    return {"requests": len(rows), "hits": sum(r["cached"] for r in rows),
            "misses": sum(not r["cached"] for r in rows),
            "generate_calls": sum(r["generate_calls"] for r in rows),
            "fake_cost_usd": None if any(c is None for c in costs) else fsum(costs)}


def run_configuration(config, schedule_name, fixtures, fake_cost_usd):
    schedule = SCHEDULES[schedule_name]
    by_id = {row["id"]: row["question"] for row in fixtures}
    clients = Clients(fake_cost_usd)
    cache = SemanticCache(encoder=encoder)
    rows = []
    # These objects are allocated for EVERY configuration/order/schedule pair.
    with RequestStore(":memory:") as store:
        pipeline = ProxyPipeline(router=Router(), cache=cache, store=store,
                                 client_factory=clients, pro_chain_config="C1",
                                 enable_cache=CONFIGS[config])
        initial_size = len(cache)
        initial_store_requests = store.get_stats()["total_requests"]
        evaluation_start_size = None
        for phase, ids in (("warmup", schedule["warmup_ids"]),
                           ("evaluation", schedule["request_ids"])):
            if phase == "evaluation":
                evaluation_start_size = len(cache)
            for position, fixture_id in enumerate(ids):
                question = by_id[fixture_id]
                before, calls = len(cache), len(clients.calls)
                result = pipeline.answer(question)
                delta = len(clients.calls) - calls
                if result["error"] is not None or (result["cached"] and delta != 0):
                    raise AssertionError("Replay failed or cache hit generated a response")
                rows.append({"phase": phase, "position": position, "fixture_id": fixture_id,
                             "question_sha256": sha256(question.encode()).hexdigest(),
                             "cache_size_before": before, "cache_size_after": len(cache),
                             "cached": result["cached"], "generate_calls": delta,
                             "fake_cost_usd": result["cost_usd"],
                             "route_reason": result["route_reason"]})
        persisted_requests = store.get_stats()["total_requests"]
    return {"config": config, "schedule": schedule_name, "cache_enabled": CONFIGS[config],
            "cache_initialization": "fresh_empty_then_declared_fixture_warmup",
            "storage": "private_sqlite_memory", "initial_cache_size": initial_size,
            "initial_store_requests": initial_store_requests,
            "evaluation_start_cache_size": evaluation_start_size, "final_cache_size": len(cache),
            "warmup_ids": list(schedule["warmup_ids"]),
            "request_ids": list(schedule["request_ids"]), "records": rows,
            "warmup": summarize([r for r in rows if r["phase"] == "warmup"]),
            "evaluation": summarize([r for r in rows if r["phase"] == "evaluation"]),
            "actual_generate_calls": len(clients.calls), "generate_log": clients.calls,
            "persisted_requests": persisted_requests}


def run_replay(fixtures=None, *, fake_cost_usd=0.01):
    fixtures = deepcopy(FIXTURES if fixtures is None else fixtures)
    fixture_hash = digest(fixtures)
    runs = []
    with network_blocked():
        for order_index, order in enumerate(ORDERS):
            for schedule in SCHEDULES:
                for config in order:
                    runs.append({"order_index": order_index,
                                 **run_configuration(config, schedule, fixtures, fake_cost_usd)})
    for schedule in SCHEDULES:
        for config in CONFIGS:
            pair = [r for r in runs if r["schedule"] == schedule and r["config"] == config]
            if {k: v for k, v in pair[0].items() if k != "order_index"} != {
                k: v for k, v in pair[1].items() if k != "order_index"
            }:
                raise AssertionError("Configuration results depend on external execution order")
    if digest(fixtures) != fixture_hash:
        raise AssertionError("Replay mutated fixture inputs")
    return {"task_id": "AP140", "synthetic": True, "provider_price_usd": None,
            "network_latency_ms": None, "real_savings_usd": None,
            "fixture_sha256": fixture_hash, "fixtures": fixtures,
            "fixture_ids_sha256": {r["id"]: digest(r) for r in fixtures},
            "configuration_orders": [list(order) for order in ORDERS],
            "fake_cost_per_generate_usd": fake_cost_usd,
            "warmup_excluded_from_evaluation": True, "order_invariant": True, "runs": runs}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    text = json.dumps(run_replay(), ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
