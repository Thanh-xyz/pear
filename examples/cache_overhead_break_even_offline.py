"""AP314: observed calls, assumed exclusive durations; never a live benchmark.

Run: .venv/bin/python -m examples.cache_overhead_break_even_offline
"""
from __future__ import annotations

from collections import Counter
from contextlib import ExitStack, contextmanager
from hashlib import sha256
import json
import math
import socket
from unittest.mock import patch

from proxy.pipeline import ProxyPipeline
from src.cache import SemanticCache


# Orthogonal tasks, and one answer-preserving paraphrase. Same number signature.
FIXTURE = {
    "a": ("Tính tổng 2 và 3", "5", (1., 0., 0.)),
    "b": ("Tính tích 2 và 3", "6", (0., 1., 0.)),
    "c": ("Lấy 2 trừ 3", "-1", (0., 0., 1.)),
    "para": ("Cộng 2 với 3", "5", (1., 0., 0.)),
}
BY_TEXT = {value[0]: value for value in FIXTURE.values()}
SCHEDULES = {
    "low": ("a", "b", "c", "a", "para"),
    "high": ("a", "b", "c", "a", "para") + ("a",) * 15,
}
# Exclusive event costs: lookup excludes nested encoder; put excludes encoder.
ASSUMED_MS = {"encoder": 80., "lookup": 10., "generation": 100.,
              "router": 5., "put": 2.}


@contextmanager
def offline_only():
    def denied(*args, **kwargs):
        raise AssertionError("AP314 forbids network/default clients")

    with ExitStack() as stack:
        for name in ("connect", "connect_ex", "sendto", "sendmsg", "bind", "listen"):
            stack.enter_context(patch.object(socket.socket, name, denied))
        for name in ("create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex"):
            stack.enter_context(patch.object(socket, name, denied))
        stack.enter_context(patch("src.chains.chain._default_client_factory", denied))
        stack.enter_context(patch("src.llm_client.get_client", denied))
        yield


class Ledger:
    def __init__(self, durations):
        self.durations = durations
        self.events = []
        self.request_id = None
        self.phase = None

    def record(self, kind, **details):
        self.events.append({"request_id": self.request_id, "event": kind,
                            "phase": self.phase,
                            "assumed_exclusive_ms": self.durations[kind], **details})

    def encode(self, text):
        self.record("encoder")
        return BY_TEXT[text][2]


class ObservedCache(SemanticCache):
    """Instrumentation delegates once; no preflight and no production edits."""

    def __init__(self, ledger):
        super().__init__(threshold=.95, require_same_numbers=True, encoder=ledger.encode)
        self.ledger = ledger
        self.last_match = None

    def get(self, question, *, embedding=None):
        self.ledger.record("lookup")
        self.ledger.phase = "get"
        try:
            result = super().get(question, embedding=embedding)
        finally:
            self.ledger.phase = None
        self.last_match = result.match_type if result.hit else "miss"
        return result

    def put(self, *args, **kwargs):
        self.ledger.record("put")
        self.ledger.phase = "put"
        try:
            return super().put(*args, **kwargs)
        finally:
            self.ledger.phase = None


class Router:
    def __init__(self, ledger):
        self.ledger = ledger

    def route(self, questions, threshold):
        assert len(questions) == 1
        self.ledger.record("router")
        return [1]  # existing flash tier, no routing-label changes


class Clients:
    def __init__(self, ledger):
        self.ledger = ledger

    def __call__(self, tier):
        assert tier == "flash"
        ledger = self.ledger

        class Client:
            def generate(self, prompt):
                matches = [value for text, value in BY_TEXT.items() if prompt.endswith(text)]
                assert len(matches) == 1, "Unknown synthetic prompt"
                ledger.record("generation", tier=tier)
                return {"text": matches[0][1], "error": None}

        return Client()


def break_even(n, semantic_fraction_of_hits, durations):
    """Threshold h for this cold-start, serial, no-error, one-generation model.

    E=2M+S-1, M=N-H, S=qH. Formula intentionally includes put and routing.
    A threshold above 1 means no feasible hit rate under these assumptions.
    """
    e, l, g, r, p = (durations[k] for k in
                      ("encoder", "lookup", "generation", "router", "put"))
    denominator = g + r + e * (2 - semantic_fraction_of_hits) + p
    return (l + 2 * e + p - e / n) / denominator if denominator else None


def _run(schedule, enabled, durations):
    ledger = Ledger(durations)
    cache = ObservedCache(ledger)
    pipeline = ProxyPipeline(cache=cache, router=Router(ledger),
                             client_factory=Clients(ledger), enable_cache=enabled,
                             pro_chain_config="C1")
    rows = []
    for position, key in enumerate(schedule):
        text, gold, _ = FIXTURE[key]
        ledger.request_id = position
        start = len(ledger.events)
        result = pipeline.answer(text)
        assert result["error"] is None and result["answer"] == gold
        events = ledger.events[start:]
        rows.append({"request_id": position, "question_id": key, "answer": result["answer"],
                     "gold": gold, "match": cache.last_match if enabled else "disabled",
                     "counts": dict(Counter(e["event"] for e in events)),
                     "assumed_serial_ms": sum(e["assumed_exclusive_ms"] for e in events)})
    counts = {kind: sum(e["event"] == kind for e in ledger.events) for kind in durations}
    matches = Counter(row["match"] for row in rows)
    return {"cache_enabled": enabled, "records": rows, "event_ledger": ledger.events,
            "counts": counts, "matches": {k: matches[k] for k in
                                             ("exact", "semantic", "miss", "disabled")},
            "assumed_serial_ms": sum(row["assumed_serial_ms"] for row in rows),
            "real_cost_usd": None, "real_token_usage": None,
            "measured_end_to_end_ms": None}


def run_example(durations=None):
    durations = dict(ASSUMED_MS if durations is None else durations)
    if set(durations) != set(ASSUMED_MS) or any(
        isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v) or v < 0
        for v in durations.values()
    ):
        raise ValueError("All five assumed durations must be finite nonnegative numbers")
    paired = []
    with offline_only():
        for name, schedule in SCHEDULES.items():
            off, on = (_run(schedule, enabled, durations) for enabled in (False, True))
            n = len(schedule)
            h = on["matches"]["exact"] + on["matches"]["semantic"]
            m, s = on["matches"]["miss"], on["matches"]["semantic"]
            assert on["counts"]["encoder"] == 2 * m + s - 1
            saved = off["assumed_serial_ms"] - on["assumed_serial_ms"]
            formula = (h * (durations["generation"] + durations["router"])
                       - n * durations["lookup"] - (2 * m + s - 1) * durations["encoder"]
                       - m * durations["put"])
            assert math.isclose(saved, formula, abs_tol=1e-9)
            paired.append({"schedule": name, "requests": n, "off": off, "on": on,
                           "hit_rate": h / n, "semantic_fraction_of_hits": s / h,
                           "generations_avoided": off["counts"]["generation"] - on["counts"]["generation"],
                           "assumed_time_saved_ms": saved, "formula_time_saved_ms": formula,
                           "break_even_hit_rate": break_even(n, s / h, durations),
                           "real_cost_savings_usd": None})
    fixture = {"questions": FIXTURE, "schedules": SCHEDULES, "threshold": .95}
    return {"task_id": "AP314", "scope": "synthetic exclusive-duration serial model, not CPU latency",
            "assumed_event_ms": durations, "fixture": fixture,
            "fixture_sha256": sha256(json.dumps(fixture, sort_keys=True,
                                                ensure_ascii=False).encode()).hexdigest(),
            "provider_price_usd": None, "paired": paired}


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
