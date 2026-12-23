"""AP333: finite-capacity wrapper around the unchanged SemanticCache, offline only.

Run: .venv/bin/python -m examples.cache_capacity_replay_offline
"""
from __future__ import annotations

from collections import OrderedDict
from contextlib import ExitStack, contextmanager
from hashlib import sha256
import json
import socket
from unittest.mock import patch

import pandas as pd

from src.cache import SemanticCache


QUESTIONS = {
    "A": ("Tính tổng 2 và 3", "5"),
    "B": ("Tính tích 2 và 3", "6"),
    "C": ("Lấy 2 trừ 3", "-1"),
}
VECTORS = {text: tuple(float(i == j) for i in range(3))
           for j, (text, _) in enumerate(QUESTIONS.values())}
SCHEDULES = {
    "short_reuse": tuple("AAABBBCCC"),
    "long_reuse": tuple("ABCABCABC"),
    "policy_witness": tuple("ABACAB"),
}
# A declared latency model, not measurements or fitted production parameters.
LOOKUP_MODELED_MS = 1.0
SOLVER_MODELED_MS = 20.0
INSERT_MODELED_MS = 0.5


def encoder(question):
    return VECTORS[question]


@contextmanager
def offline_only():
    """Reject socket access and accidental production client construction."""
    def denied(*args, **kwargs):
        raise AssertionError("AP333 forbids network/default clients")

    with ExitStack() as stack:
        for name in ("connect", "connect_ex", "sendto", "sendmsg", "bind", "listen"):
            stack.enter_context(patch.object(socket.socket, name, denied))
        for name in ("create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex"):
            stack.enter_context(patch.object(socket, name, denied))
        stack.enter_context(patch("src.llm_client.get_client", denied))
        stack.enter_context(patch("src.chains.chain._default_client_factory", denied))
        yield


class FakeClient:
    def __init__(self):
        self.calls = 0

    def generate(self, question_id):
        self.calls += 1
        return QUESTIONS[question_id][1]


class CapacityCache:
    """Example-only FIFO/LRU admission and eviction; search remains production code.

    No production delete API exists: eviction reconstructs a cache from surviving
    entries using public put(). Rebuild time/counters are NOT benchmark evidence.
    A semantic hit refreshes the matched resident, not the query's identity.
    """

    def __init__(self, capacity, policy):
        if type(capacity) is not int or capacity <= 0:
            raise ValueError("capacity must be a positive integer, not bool")
        if policy not in ("FIFO", "LRU"):
            raise ValueError("policy must be FIFO or LRU")
        self.capacity, self.policy = capacity, policy
        self.residents = OrderedDict()
        self.cache = self._empty()

    @staticmethod
    def _empty():
        # Keep production threshold and number-guard defaults unchanged.
        return SemanticCache(encoder=encoder)

    def request(self, question_id, client):
        question, gold = QUESTIONS[question_id]
        lookup = self.cache.get(question)
        evicted = source = None
        if lookup.hit:
            source = next(key for key in self.residents
                          if QUESTIONS[key][0] == lookup.entry.question)
            answer = lookup.entry.answer
            if self.policy == "LRU":
                self.residents.move_to_end(source)
        else:
            answer = client.generate(question_id)
            if len(self.residents) == self.capacity:
                evicted, _ = self.residents.popitem(last=False)
                self.cache = self._empty()
                for key, payload in self.residents.items():
                    self.cache.put(QUESTIONS[key][0], payload, "local")
            # FakeClient is synthetic, but payload tier follows production's enum.
            self.cache.put(question, answer, "local")
            self.residents[question_id] = answer
        assert len(self.cache) == len(self.residents) <= self.capacity
        return {"question_id": question_id, "hit": lookup.hit,
                "match_type": lookup.match_type, "source_question_id": source,
                "evicted": evicted, "residents": list(self.residents),
                "answer": answer, "gold": gold, "answer_correct": answer == gold,
                "latency_modeled_ms": LOOKUP_MODELED_MS +
                (0.0 if lookup.hit else SOLVER_MODELED_MS + INSERT_MODELED_MS)}


def replay(schedule, capacity, policy):
    """Every cell starts empty; reuse distance counts distinct intervening IDs."""
    wrapper, client = CapacityCache(capacity, policy), FakeClient()
    schedule = tuple(schedule)
    events, last = [], {}
    with offline_only():
        for position, key in enumerate(schedule):
            previous = last.get(key)
            distance = (None if previous is None else
                        len(set(schedule[previous + 1:position])))
            event = wrapper.request(key, client)
            events.append({"position": position, "reuse_distance": distance,
                           "compulsory": previous is None, **event})
            last[key] = position
    hits = sum(e["hit"] for e in events)
    misses = len(events) - hits
    assert client.calls == misses
    total = sum(e["latency_modeled_ms"] for e in events)
    summary = {"requests": len(events), "hits": hits, "misses": misses,
               "evictions": sum(e["evicted"] is not None for e in events),
               "capacity": capacity, "policy": policy, "solver_calls": client.calls,
               "compulsory_misses": sum(e["compulsory"] for e in events),
               "noncompulsory_misses": sum(not e["hit"] and not e["compulsory"]
                                           for e in events),
               "correct_answers_observed": sum(e["answer_correct"] for e in events),
               "latency_total_modeled_ms": total,
               "latency_mean_modeled_ms": total / len(events) if events else None,
               "latency_hit_modeled_ms": LOOKUP_MODELED_MS if hits else None,
               "latency_miss_modeled_ms": (LOOKUP_MODELED_MS + SOLVER_MODELED_MS +
                                            INSERT_MODELED_MS) if misses else None}
    return {"summary": summary, "events": events}


def run_example():
    runs = [{"schedule": name, **replay(schedule, capacity, policy)}
            for name, schedule in SCHEDULES.items()
            for capacity in (1, 2, 3) for policy in ("FIFO", "LRU")]
    fixture = {"questions": QUESTIONS, "vectors": VECTORS, "schedules": SCHEDULES,
               "latency_model_ms": [LOOKUP_MODELED_MS, SOLVER_MODELED_MS,
                                    INSERT_MODELED_MS]}
    return {"task_id": "AP333", "synthetic": True,
            "fixture_sha256": sha256(json.dumps(fixture, sort_keys=True,
                                                ensure_ascii=False).encode()).hexdigest(),
            "production_threshold": SemanticCache().threshold,
            "latency_kind": "modeled; not measured wall-clock",
            "rebuild_overhead_modeled": False, "wall_clock_latency_ms": None,
            "provider_cost_usd": None, "token_usage": None, "runs": runs}


def main():
    report = run_example()
    print(pd.DataFrame({"schedule": run["schedule"], **run["summary"]}
                       for run in report["runs"]).to_string(index=False, na_rep="null"))
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
