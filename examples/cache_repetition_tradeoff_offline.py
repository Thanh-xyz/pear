"""AP215: paired, offline repetition replay using the real cache and pipeline.

Run with .venv/bin/python -m examples.cache_repetition_tradeoff_offline.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
from hashlib import sha256
import json
import socket
from unittest.mock import patch

import pandas as pd

from proxy.pipeline import ProxyPipeline
from src.cache import SemanticCache


THRESHOLD = 0.90  # Fixed demonstration constant; never tuned here.
QUESTIONS = (
    {"id": "sum", "question": "Tính tổng 2 và 3", "gold": "5"},
    {"id": "product", "question": "Tính tích 2 và 3", "gold": "6"},
    {"id": "difference", "question": "Lấy 2 trừ 3", "gold": "-1"},
)
VECTORS = {"sum": (1.0, 0.0), "product": (0.99, 0.1),
           "difference": (0.0, 1.0)}
# The same three first occurrences are a fixed prefix. Only repetition changes.
# Extra repeats deliberately favor the collision: a sensitivity case, not traffic.
SCHEDULES = {
    "low": ("sum", "product", "difference", "sum", "product"),
    "medium": ("sum", "product", "difference", "sum") + ("product",) * 4,
    "high": ("sum", "product", "difference", "sum") + ("product",) * 12,
}
BY_ID = {q["id"]: q for q in QUESTIONS}
BY_TEXT = {q["question"]: q for q in QUESTIONS}


def encoder(question):
    return VECTORS[BY_TEXT[question]["id"]]


@contextmanager
def offline_only():
    """Fail closed for network access and accidental default model clients."""
    def denied(*args, **kwargs):
        raise AssertionError("AP215 forbids network/default clients")

    with ExitStack() as stack:
        for name in ("connect", "connect_ex", "sendto", "sendmsg", "bind", "listen"):
            stack.enter_context(patch.object(socket.socket, name, denied))
        for name in ("create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex"):
            stack.enter_context(patch.object(socket, name, denied))
        stack.enter_context(patch("src.chains.chain._default_client_factory", denied))
        stack.enter_context(patch("src.llm_client.get_client", denied))
        yield


class ObservedCache(SemanticCache):
    """Observe the single actual lookup, without preflights or cache mutation."""

    def get(self, question, *, embedding=None):
        self.last_lookup = super().get(question, embedding=embedding)
        return self.last_lookup


class Router:
    def __init__(self):
        self.calls = []

    def route(self, questions, threshold):
        self.calls.extend(questions)
        return [1] * len(questions)


class Clients:
    def __init__(self):
        self.calls = []
        self.request_id = None

    def __call__(self, tier):
        if tier != "flash":
            raise AssertionError("Unexpected generation tier")
        owner = self

        class Client:
            def generate(self, prompt):
                matches = [q for text, q in BY_TEXT.items() if prompt.endswith(text)]
                if len(matches) != 1:
                    raise AssertionError("Unknown synthetic prompt")
                q, = matches
                owner.calls.append({"request_id": owner.request_id,
                                    "question_id": q["id"], "tier": tier,
                                    "prompt_sha256": sha256(prompt.encode()).hexdigest(),
                                    "answer": q["gold"], "cost_usd": None,
                                    "token_usage": None})
                return {"text": q["gold"], "error": None}

        return Client()


def _run_cell(level, enable_cache):
    cache = ObservedCache(threshold=THRESHOLD, encoder=encoder, require_same_numbers=True)
    router, clients = Router(), Clients()
    pipeline = ProxyPipeline(cache=cache, router=router, client_factory=clients,
                             enable_cache=enable_cache, pro_chain_config="C1")
    rows = []
    for position, question_id in enumerate(SCHEDULES[level]):
        request_id = f"{level}:{position:03d}"
        question = BY_ID[question_id]
        clients.request_id = request_id
        before, before_route = len(clients.calls), len(router.calls)
        result = pipeline.answer(question["question"])
        if result["error"] is not None:
            raise AssertionError(result["error"])
        lookup = cache.last_lookup if enable_cache else None
        source = BY_TEXT[lookup.entry.question] if result["cached"] else None
        rows.append({"request_id": request_id, "position": position,
                     "question_id": question_id, "gold": question["gold"],
                     "answer": result["answer"], "cached": result["cached"],
                     "answer_correct": result["answer"] == question["gold"],
                     "source_question_id": source["id"] if source else None,
                     "entry_correct": source["id"] == question_id if source else None,
                     "match_type": lookup.match_type if lookup else None,
                     "generation_count": len(clients.calls) - before,
                     "router_calls": len(router.calls) - before_route,
                     "trace": result["trace"], "cost_usd": result["cost_usd"],
                     "tokens_in": result["tokens_in"], "tokens_out": result["tokens_out"],
                     "lookup_host_ms": lookup.latency_ms if lookup else None,
                     "pipeline_host_ms": result["latency_ms"]})
    frame = pd.DataFrame(rows)
    per_question = frame.groupby("question_id", sort=False)["answer_correct"].mean()
    hits = sum(r["cached"] for r in rows)
    # Pipeline misses have unknown cost, so never sum only known hit zeroes.
    costs = [r["cost_usd"] for r in rows]
    cost = sum(costs) if all(c is not None for c in costs) else None
    summary = {"requests": len(rows), "unique_questions": len(per_question),
               "repeated_requests": len(rows) - len(per_question),
               "repeat_fraction": (len(rows) - len(per_question)) / len(rows),
               "hits": hits, "misses": len(rows) - hits, "hit_rate": hits / len(rows),
               "true_hits": sum(r["entry_correct"] is True for r in rows),
               "false_hits": sum(r["entry_correct"] is False for r in rows),
               "request_weighted_correctness": float(frame.answer_correct.mean()),
               "unique_question_weighted_correctness": float(per_question.mean()),
               "per_question_correctness": per_question.to_dict(),
               "generation_count": len(clients.calls), "router_calls": len(router.calls),
               "cache_lookups": cache.hits + cache.misses,
               "cache_size": len(cache), "observed_cost_usd": cost,
               "token_usage": None, "model_latency_ms": None}
    return {"level": level, "cache_enabled": enable_cache, "records": rows,
            "summary": summary, "call_ledger": clients.calls}


def run_cell(level, *, enable_cache):
    with offline_only():
        return _run_cell(level, enable_cache)


def run_example():
    fixture = {"questions": QUESTIONS, "vectors": VECTORS, "schedules": SCHEDULES,
               "threshold": THRESHOLD, "require_same_numbers": True,
               "router_tier": "flash", "mode": "full", "pro_chain_config": "C1"}
    runs = [run_cell(level, enable_cache=enabled)
            for level in SCHEDULES for enabled in (False, True)]
    paired = []
    for level in SCHEDULES:
        off, on = [r["summary"] for r in runs if r["level"] == level]
        paired.append({"level": level, "requests": off["requests"],
                       "generations_avoided": off["generation_count"] - on["generation_count"],
                       "generation_reduction_fraction": 1 - on["generation_count"] / off["generation_count"],
                       "real_cost_savings_usd": None})
    return {"task_id": "AP215", "synthetic": True, "fixture": fixture,
            "fixture_sha256": sha256(json.dumps(fixture, sort_keys=True,
                                                ensure_ascii=False).encode()).hexdigest(),
            "provider_price_usd": None, "runs": runs, "paired": paired}


def main():
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
