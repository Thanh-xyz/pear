"""Locked synthetic logit sensitivity, not a quantized-model benchmark.

Run from the repository root: python -m examples.phobert_margin_sensitivity_offline
"""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd

from src.routers.phobert import PhoBERTRouter


SEED = 206
THRESHOLD = 0.5
LEVELS = (0.0, 0.00001, 0.001, 0.01)
PAIRS = 8
# Scores are independent Local/Flash/Pro probabilities, never softmax.
FIXTURES = (
    ("far_local", (4.0, -4.0, -4.0), 0),
    ("near_local", (0.000001, 1.0, -1.0), 0),
    ("near_flash", (-1.0, -0.000001, 1.0), 2),
    ("exact_threshold", (0.0, -1.0, -1.0), 0),
    ("multiple_eligible", (1.0, 3.0, 4.0), 0),
    ("fallback_pro", (-2.0, -3.0, -4.0), 2),
)


def fixture_spec():
    """Canonical configuration hashed before any decisions are observed."""
    return {"seed": SEED, "threshold": THRESHOLD, "temperature": 1.0,
            "levels": LEVELS, "pairs": PAIRS, "fixtures": FIXTURES,
            "noise": "paired +/- uniform(0.5,1.0) per logit; shared across levels",
            "rng": "numpy.random.default_rng/PCG64", "schema_version": 1}


def fixture_hash():
    payload = json.dumps(fixture_spec(), sort_keys=True, separators=(",", ":"),
                         allow_nan=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _router(logits):
    lookup = {name: row.copy() for (name, _, _), row in zip(FIXTURES, logits)}

    def predict(batch):
        return np.asarray([lookup[name] for name in batch])

    return PhoBERTRouter(logits_fn=predict, word_segment=False, device="cpu",
                         temperature=1.0, batch_size=2)


def run_sensitivity():
    """Replay fixed perturbations; no fitting, labels, runtime loads or timing.

    Each level has len(FIXTURES)*2*PAIRS paired sample-trial observations.
    They are controlled stress cases, not independent population samples.
    """
    questions = [name for name, _, _ in FIXTURES]
    logits = np.asarray([row for _, row, _ in FIXTURES])
    baseline = _router(logits)
    reference_p = baseline.predict_proba(questions)
    reference_routes = baseline.route(questions, THRESHOLD)
    expected = [tier for _, _, tier in FIXTURES]
    if reference_routes != expected:
        raise AssertionError("Locked fixture routing contract changed")
    rng = np.random.default_rng(SEED)
    magnitudes = rng.uniform(0.5, 1.0, size=(PAIRS, len(FIXTURES), 3))
    directions = np.concatenate((magnitudes, -magnitudes), axis=0)
    records = []
    for level in LEVELS:
        for trial, direction in enumerate(directions):
            noise = level * direction
            router = _router(logits + noise)
            probabilities = router.predict_proba(questions)
            routes = router.route(questions, THRESHOLD)
            for index, name in enumerate(questions):
                error = np.abs(probabilities[index] - reference_p[index])
                records.append({
                    "noise_level": level, "trial": trial, "fixture_id": name,
                    "threshold": THRESHOLD, "baseline_tier": reference_routes[index],
                    "perturbed_tier": routes[index],
                    "changed": routes[index] != reference_routes[index],
                    "max_abs_logit_delta": float(np.max(np.abs(noise[index]))),
                    "max_abs_probability_delta": float(error.max()),
                    "sum_abs_probability_delta": float(error.sum()),
                    "baseline_probabilities": reference_p[index].tolist(),
                    "perturbed_probabilities": probabilities[index].tolist(),
                })
    details = pd.DataFrame(records)
    rows = []
    for level, group in details.groupby("noise_level", sort=False):
        denominator = len(group)
        changes = int(group.changed.sum())
        rows.append({
            "noise_level": level, "threshold": THRESHOLD,
            "n_fixtures": len(FIXTURES), "n_trials": len(directions),
            "decision_denominator": denominator,
            "probability_denominator": 3 * denominator,
            "route_changes": changes, "route_change_rate": changes / denominator,
            "max_abs_probability_delta": float(group.max_abs_probability_delta.max()),
            "mean_abs_probability_delta": float(group.sum_abs_probability_delta.sum()
                                                / (3 * denominator)),
        })
    transitions = details.groupby(
        ["noise_level", "baseline_tier", "perturbed_tier"], as_index=False
    ).size().rename(columns={"size": "count"})
    return {"measurement_kind": "synthetic_logit_sensitivity",
            "model_inference_measured": False, "seed": SEED,
            "fixture_sha256": fixture_hash(), "spec": fixture_spec(),
            "table": pd.DataFrame(rows), "details": details,
            "transitions": transitions}


def main():
    result = run_sensitivity()
    print(json.dumps({key: value.to_dict(orient="records")
                      if isinstance(value, pd.DataFrame) else value
                      for key, value in result.items()},
                     ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
