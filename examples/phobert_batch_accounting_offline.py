"""Deterministic accounting illustration, never a CPU/model benchmark.

Run from the repository root with:
    .venv/bin/python -m examples.phobert_batch_accounting_offline
"""
from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np

from src.routers.phobert import PhoBERTRouter


QUESTIONS = (
    "Tính tổng 1 và 2.",
    "Tính hiệu 9 và 3.",
    "Tính tích 2 và 4.",
    "Tìm cạnh hình vuông có chu vi 20.",
    "Tính trung bình của 3 và 7.",
)
# Three independent correctness heads, not a softmax/routing-label fixture.
LOGITS = (
    (-2.0, 0.0, 2.0),
    (-1.0, 1.0, 0.5),
    (0.0, -2.0, 1.0),
    (1.0, 2.0, -1.0),
    (2.0, -1.0, -2.0),
)
SCHEDULE = {"dispatch_overhead_ms": 6, "per_question_ms": 2}


@dataclass
class SyntheticClock:
    """Integer milliseconds; wall time, sleeping and machine speed are irrelevant."""

    now_ms: int = 0

    def __call__(self) -> int:
        return self.now_ms

    def advance(self, milliseconds: int) -> None:
        self.now_ms += milliseconds


def run_scenario(batch_size: int) -> dict:
    """Time one predict_proba invocation containing all five questions.

    Only the fake logits backend advances the clock. Python overhead,
    preprocessing, checkpoint loading and request queueing are not simulated.
    """
    if type(batch_size) is not int or batch_size not in (1, 2, 4):
        raise ValueError("batch_size must be one of the fixed sizes 1, 2, 4")
    clock = SyntheticClock()
    dispatches = []
    lookup = dict(zip(QUESTIONS, LOGITS))

    def fake_logits(batch: list[str]) -> np.ndarray:
        start = clock()
        clock.advance(SCHEDULE["dispatch_overhead_ms"] + SCHEDULE["per_question_ms"] * len(batch))
        dispatches.append({
            "questions": list(batch),
            "size": len(batch),
            "start_ms": start,
            "end_ms": clock(),
            "elapsed_ms": clock() - start,
        })
        return np.asarray([lookup[question] for question in batch], dtype=float)

    router = PhoBERTRouter(logits_fn=fake_logits, word_segment=False, batch_size=batch_size)
    start = clock()
    probabilities = router.predict_proba(QUESTIONS)
    elapsed = clock() - start
    return {
        "synthetic_only": True,
        "batch_size": batch_size,
        "n_questions": len(QUESTIONS),
        "dispatch_count": len(dispatches),
        "dispatches": dispatches,
        "questions": list(QUESTIONS),
        "probabilities": probabilities.tolist(),
        "batch_elapsed_ms": elapsed,
        "amortized_ms_per_question": elapsed / len(QUESTIONS),
        "throughput_questions_per_s": len(QUESTIONS) * 1000 / elapsed,
        "request_latency_quantiles": None,
        "request_latency_observations": None,
    }


def run_example() -> dict:
    return {
        "synthetic_only": True,
        "model_inference_measured": False,
        "checkpoint_cpu_latency_ms": None,
        "monetary_cost": None,
        "schedule": dict(SCHEDULE),
        "measurement_scope": "one five-question invocation per batch size; fake logits time only",
        "limitations": [
            "No checkpoint, tokenizer, network, or real CPU inference was used.",
            "The fixed synthetic schedule is illustrative, not a prediction of speedup.",
            "Batch elapsed divided by question count is amortized cost, not request p50/p95.",
            "Individual request arrival/completion times and queueing were not observed.",
            "Cold start, preprocessing and Python overhead are not measured.",
        ],
        "scenarios": [run_scenario(size) for size in (1, 2, 4)],
    }


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
