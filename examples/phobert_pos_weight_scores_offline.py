"""AP539: deterministic population weighted-BCE example, NOT a model correction.

Only NumPy/pandas; no checkpoint, dataset, training or calibration fit is loaded.
Run from the repository root with .venv/bin/python and this file's path.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

TIERS = ("local", "flash", "pro")
THRESHOLD = 0.7


def _inputs(probability, pos_weight):
    p, w = np.broadcast_arrays(
        np.asarray(probability, dtype=float), np.asarray(pos_weight, dtype=float)
    )
    if not np.all(np.isfinite(p) & (p >= 0) & (p <= 1)):
        raise ValueError("probability must be finite in [0, 1]")
    if not np.all(np.isfinite(w) & (w > 0)):
        raise ValueError("pos_weight must be finite and positive")
    return p, w


def ideal_weighted_score(probability, pos_weight):
    """Population optimum q*=w*p/(1-p+w*p), not empirical calibration."""
    p, w = _inputs(probability, pos_weight)
    return w * p / (1 - p + w * p)


def ideal_probability_from_score(score, pos_weight):
    """Algebraic inverse ONLY under the ideal weighted-loss assumptions."""
    q, w = _inputs(score, pos_weight)
    return q / (w * (1 - q) + q)


def expected_weighted_bce(logit, probability, pos_weight):
    """E[-w*Y*log(sigmoid(z))-(1-Y)*log(1-sigmoid(z))]."""
    p, w = _inputs(probability, pos_weight)
    z = np.asarray(logit, dtype=float)
    if not np.all(np.isfinite(z)):
        raise ValueError("logit must be finite")
    return w * p * np.logaddexp(0, -z) + (1 - p) * np.logaddexp(0, z)


def illustrative_route(scores, threshold=THRESHOLD):
    """Local-first >= threshold, then flash, else pro (including fallback).

    Tier names are dispatch choices, not correctness labels or a new router.
    The final pro choice does not certify that pro passed the threshold.
    """
    values = np.asarray(scores, dtype=float)
    if values.shape != (3,):
        raise ValueError("scores must contain exactly local, flash, pro")
    _inputs(values, 1)
    if isinstance(threshold, (bool, np.bool_)) or not np.isscalar(threshold):
        raise ValueError("threshold must be finite in [0, 1]")
    _inputs(threshold, 1)
    eligible = np.flatnonzero(values >= threshold)
    return TIERS[int(eligible[0])] if len(eligible) else "pro"


def build_demo():
    """Nine tier rows: identical conditional Bernoulli probabilities, 3 weights."""
    p = np.array([0.60, 0.75, 0.90])
    cases = {
        "unit_control": np.ones(3),
        "promote_local": np.array([3.0, 0.5, 0.25]),
        "suppress_early": np.array([0.5, 0.5, 2.0]),
    }
    records = []
    for case, weights in cases.items():
        q = ideal_weighted_score(p, weights)
        recovered = ideal_probability_from_score(q, weights)
        z = np.log(q) - np.log1p(-q)
        # Independent numerical derivative of the logaddexp loss, not of q*.
        h = 1e-5
        derivative = (
            expected_weighted_bce(z + h, p, weights)
            - expected_weighted_bce(z - h, p, weights)
        ) / (2 * h)
        for j, tier in enumerate(TIERS):
            records.append({
                "case": case, "tier": tier, "p_original": p[j],
                "pos_weight": weights[j], "weighted_logit": z[j],
                "weighted_score": q[j], "p_ideal_recovered": recovered[j],
                "threshold": THRESHOLD, "original_pass": bool(p[j] >= THRESHOLD),
                "weighted_pass": bool(q[j] >= THRESHOLD),
                "recovered_pass": bool(recovered[j] >= THRESHOLD),
                "route_original": illustrative_route(p),
                "route_weighted": illustrative_route(q),
                "route_ideal_recovered": illustrative_route(recovered),
                "loss_numeric_derivative": derivative[j],
            })
    return pd.DataFrame.from_records(records)


def main():
    print("SYNTHETIC POPULATION OPTIMUM ONLY; not checkpoint calibration.")
    print(build_demo().to_string(index=False, float_format=lambda x: f"{x:.8f}"))
    print("Routes are illustrative; training/inference/thresholds are unchanged.")


if __name__ == "__main__":
    main()
