"""Synthetic R4 wiring parity only: no checkpoint, training or CPU benchmark.

Run from the repository root with ``.venv/bin/python -m examples.phobert_simulator_offline``.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from eval.simulate import simulate_router
from src.labeling import LATENCY_SCOPE, TIERS
from src.routers.base import Router
from src.routers.phobert import PhoBERTRouter


THRESHOLDS = (0.0, 0.5, 0.6, 1.0)
EXPRESSIONS = (r"$x^2  + \frac{1}{y}$", "x∈ℝ", "3m²", r"\(m_1 \leq m_2\)", "x² + y²")
PROBABILITIES = np.array([
    [.5, .75, .25], [.25, .5, .75], [.25, .25, .25],
    [.75, .25, .5], [.25, .75, .5],
])
# Written out by hand: first eligible tier (>=), otherwise Pro, NOT argmax.
EXPECTED_ROUTES = {
    0.0: [0, 0, 0, 0, 0], 0.5: [0, 1, 2, 0, 1],
    0.6: [1, 2, 2, 0, 1], 1.0: [2, 2, 2, 2, 2],
}


def synthetic_reviewed_join():
    """Build a reviewed-wide-join *schema* fixture, not human-reviewed data.

    Correctness, prices and saved latency are invented test observations only.
    """
    correct = [(True, False, True), (False, True, True), (True, False, False),
               (True, False, False), (False, True, True)]
    rows = []
    for index, expression in enumerate(EXPRESSIONS):
        row = dict(id=f"{index + 1:04d}", source="synthetic_only", split="train",
                   question=f"Học sinh tính {expression} bằng bao nhiêu")
        for tier_index, tier in enumerate(TIERS):
            row.update({
                f"correct_{tier}": correct[index][tier_index],
                f"cost_usd_{tier}": (index + 1) * (.01, .1, 1)[tier_index],
                f"latency_s_{tier}": (index + 1) * (1, 10, 100)[tier_index],
                f"latency_scope_{tier}": LATENCY_SCOPE,
            })
        rows.append(row)
    return pd.DataFrame(rows)


def fake_segmenter(prose):
    return prose.replace("Học sinh", "Học_sinh").replace("bao nhiêu", "bao_nhiêu")


def make_router(rows, *, batch_size=2):
    # Expected strings are assembled independently of the production segmenter.
    expected = [fake_segmenter(question) for question in rows.question]
    lookup = {question: index for index, question in enumerate(expected)}
    logits = np.log(PROBABILITIES / (1 - PROBABILITIES))
    batches = []

    def fake_logits(batch):
        batches.append(list(batch))
        return np.asarray([logits[lookup[question]] for question in batch])

    return PhoBERTRouter(logits_fn=fake_logits, segmenter=fake_segmenter,
                         batch_size=batch_size), batches


class HandPolicy(Router):
    """Independent, table-driven policy; never calls Router.route or sigmoid."""

    def __init__(self, questions):
        self.positions = {question: index for index, question in enumerate(questions)}

    def predict_proba(self, questions):
        raise AssertionError("The hand policy must not compute probabilities")

    def route(self, questions, threshold):
        return [EXPECTED_ROUTES[threshold][self.positions[q]] for q in questions]


def run_example(*, batch_size=2):
    rows = synthetic_reviewed_join()
    router, batches = make_router(rows, batch_size=batch_size)
    probabilities = router.predict_proba(rows.question.tolist())
    np.testing.assert_allclose(probabilities, PROBABILITIES, rtol=0, atol=1e-15)
    prediction_batches = [list(batch) for batch in batches]
    routes = {threshold: router.route(rows.question.tolist(), threshold)
              for threshold in THRESHOLDS}
    assert routes == EXPECTED_ROUTES
    summary, details = simulate_router(router, rows, THRESHOLDS, measure_overhead=False)
    reference_summary, reference_details = simulate_router(
        HandPolicy(rows.question), rows, THRESHOLDS, measure_overhead=False)
    pd.testing.assert_frame_equal(details, reference_details)
    pd.testing.assert_frame_equal(summary.drop(columns="router"),
                                  reference_summary.drop(columns="router"))
    return dict(rows=rows, probabilities=probabilities, routes=routes,
                prediction_batches=prediction_batches, summary=summary, details=details)


def main():
    result = run_example()
    print(json.dumps({
        "scope": "synthetic offline wiring parity only", "rows": len(result["rows"]),
        "thresholds": list(THRESHOLDS), "parity": "PASS",
        "phobert_cpu_latency_ms": None, "actual_provider_cost_usd": None,
        "router_overhead_s": None,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
