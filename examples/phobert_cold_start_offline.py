"""Deterministic cold-start accounting with the real router, not model timings."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np

from src.routers.phobert import PhoBERTRouter


LIMITATIONS = [
    "Synthetic clock and injected loader/logits only; not real CPU/model latency.",
    "No checkpoint, tokenizer, model library, network or API is used.",
    "Construction and Python overhead have no scheduled cost, not measured zero cost.",
    "First request is isolated before benchmark; warmup=0 here still uses a loaded instance.",
    "No backend comparison or CI wall-clock speed threshold; real latency remains unknown.",
]


class Clock:
    def __init__(self):
        self.ms = 0

    def __call__(self):
        return self.ms / 1000

    def advance(self, milliseconds):
        self.ms += milliseconds


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def run_scenario(model_dir: Path, warmup: int) -> dict:
    """Patch only the loader boundary, leaving lazy-load publication and prediction real."""
    if isinstance(warmup, bool) or not isinstance(warmup, int) or warmup not in (0, 2):
        raise ValueError("This fixed fixture supports warmup=0 or warmup=2")
    schedule = {
        "load_ms": 120, "first_logits_ms": 17,
        "warmup_ms": [11, 9][:warmup], "steady_ms": [8, 12, 6, 10, 14],
        "reuse_ms": [7, 9, 11], "fresh_instance_logits_ms": 17,
    }
    clock = Clock()
    events = []

    def exercise(name, durations, action):
        router = PhoBERTRouter(model_dir=model_dir, word_segment=False, batch_size=1)
        assert not router.is_loaded
        pending = iter(durations)
        calls = []

        def logits(batch):
            assert len(batch) == 1
            elapsed = next(pending)
            clock.advance(elapsed)
            calls.append(elapsed)
            return np.asarray([[0., 1., -1.]])

        def loader():
            start = clock.ms
            clock.advance(schedule["load_ms"])
            events.append({"instance": name, "kind": "load", "start_ms": start,
                           "end_ms": clock.ms})
            return logits

        real_predict = router.predict_proba
        requests = []

        def timed_predict(batch):
            start, loaded = clock.ms, router.is_loaded
            probabilities = real_predict(batch)
            requests.append({"start_ms": start, "end_ms": clock.ms,
                             "latency_ms": clock.ms - start, "loaded_before": loaded,
                             "probabilities": probabilities.tolist()})
            return probabilities

        with patch.object(router, "_load_pytorch_logits_fn", side_effect=loader) as load:
            with patch.object(router, "predict_proba", side_effect=timed_predict):
                result = action(router, requests)
            assert load.call_count == 1 and router.is_loaded
        assert next(pending, None) is None
        return {**result, "loader_calls": load.call_count, "logits_calls_ms": calls,
                "requests": requests}

    def primary(router, requests):
        router.predict_proba(["synthetic first"])
        first = dict(requests[-1])
        benchmark = router.benchmark_latency_ms(["synthetic steady"] * 5, warmup=warmup)
        reuse = router.benchmark_latency_ms(["synthetic reuse"] * 3, warmup=0)
        return {"first_request": first, "excluded_warmup": requests[1:1 + warmup],
                "steady_requests": requests[1 + warmup:1 + warmup + 5],
                "steady_benchmark": benchmark, "reuse_benchmark": reuse}

    def fresh(router, requests):
        router.predict_proba(["synthetic new instance"])
        return {"first_request": dict(requests[-1])}

    with patch("src.routers.phobert.perf_counter", clock):
        existing = exercise("primary", [17] + schedule["warmup_ms"]
                            + schedule["steady_ms"] + schedule["reuse_ms"], primary)
        new = exercise("fresh", [17], fresh)
    return {"warmup": warmup, "schedule": schedule,
            "schedule_sha256": hashlib.sha256(canonical(schedule).encode()).hexdigest(),
            "primary": existing, "fresh_instance": new, "loader_events": events,
            "synthetic_elapsed_ms": clock.ms}


def run_example(model_dir: Path) -> dict:
    """model_dir is an empty existing directory, never a checkpoint destination."""
    if not model_dir.is_dir():
        raise ValueError("Provide an existing empty fixture directory")
    if any(model_dir.iterdir()):
        raise ValueError("Fixture directory must be empty; do not pass a checkpoint")
    return {"synthetic_only": True, "model_inference_measured": False,
            "checkpoint_cpu_latency_ms": None, "monetary_cost": None,
            "unit": "synthetic ms/single-question request",
            "percentile_method": "linear interpolation, rank=(n-1)*q",
            "first_request_decomposition": {"loader_ms": 120, "logits_ms": 17,
                                            "total_ms": 137},
            "limitations": LIMITATIONS,
            "scenarios": [run_scenario(model_dir, n) for n in (0, 2)]}


def write_artifact(output: Path, model_dir: Path) -> dict:
    result = run_example(model_dir)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                      encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    write_artifact(args.output, args.fixture_dir)


if __name__ == "__main__":
    main()
