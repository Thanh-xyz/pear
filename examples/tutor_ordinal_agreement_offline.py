"""AP511 synthetic ordinal illustration; NOT a production evaluator or real ratings.

Run: .venv/bin/python -m examples.tutor_ordinal_agreement_offline
"""
from __future__ import annotations

import hashlib
import json
from numbers import Integral

import numpy as np
import pandas as pd

from eval.chain_eval import RUBRIC_CRITERIA, pearson_corr, spearman_corr

KEYS = ["id", "config", "mode", "criterion"]
GROUPS = ["config", "mode", "criterion"]
LABELS = [1, 2, 3, 4, 5]
WEIGHTS = (np.subtract.outer(LABELS, LABELS) ** 2) / 16
ARMS = {
    "systematic_shift": ([1, 2, 3, 4], [2, 3, 4, 5]),
    "broad_margins": ([1, 1, 5, 5], [1, 2, 4, 5]),
    "narrow_margins": ([3, 3, 3, 3], [3, 4, 2, 3]),
    "perfect_nonconstant": ([1, 2, 4, 5], [1, 2, 4, 5]),
    "constant": ([5, 5, 5, 5], [5, 5, 5, 5]),
    "partial": ([1, 2, 3, 4], [1, 2, 3, 4]),
}


def build_fixture():
    """Deterministic authored arrays; no seed/randomness, no human role assertion."""
    sides = ([], [])
    for config, values in ARMS.items():
        for mode in ("hint", "full"):
            for criterion in RUBRIC_CRITERIA:
                for side in (0, 1):
                    for i, score in enumerate(values[side]):
                        if config == "partial" and side == 1 and i == 3:
                            continue  # absent row, distinct from explicit missing score
                        sides[side].append({"id": f"synthetic-{i:03}", "config": config,
                            "mode": mode, "criterion": criterion,
                            "score": None if config == "partial" and side == 0 and i == 0 else score,
                            "provenance": "synthetic-authored-AP511",
                            "review_status": "not_reviewed"})
    # object dtype preserves integer-vs-float/bool identity before validation
    return tuple(pd.DataFrame(rows, dtype=object) for rows in sides)


def _validate(frame):
    if not set(KEYS + ["score"]).issubset(frame.columns):
        raise ValueError("Required identity and score columns missing")
    for key in KEYS:
        if not frame[key].map(lambda x: isinstance(x, str) and bool(x.strip())).all():
            raise ValueError("Identity keys must be nonempty strings")
    if not frame["mode"].isin(["hint", "full"]).all():
        raise ValueError("Unknown mode")
    if not frame["criterion"].isin(RUBRIC_CRITERIA).all():
        raise ValueError("Unknown rubric criterion")
    if frame.duplicated(KEYS).any():
        raise ValueError("Duplicate identity keys")
    for value in frame["score"]:
        if pd.isna(value):
            continue
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral) or not 1 <= value <= 5:
            raise ValueError("Scores must be integers 1–5, never bool; missing allowed")


def pair_scores(left, right):
    """Outer 1:1 identity join; explicit missing and absent rows remain missing."""
    _validate(left)
    _validate(right)
    return left[KEYS + ["score"]].rename(columns={"score": "left"}).merge(
        right[KEYS + ["score"]].rename(columns={"score": "right"}),
        on=KEYS, how="outer", validate="one_to_one", indicator=True).sort_values(KEYS).reset_index(drop=True)


def ordinal_metrics(left, right):
    """One fixed criterion/mode/config, complete pairs only; null is undefined.

    Observed proportions O=C/n; expected E=outer(row counts,col counts)/n².
    kappa=1-sum(W*O)/sum(W*E), W[i,j]=(i-j)²/16.
    """
    if len(left) != len(right):
        raise ValueError("Equal length required")
    for values in (left, right):
        if any(isinstance(v, (bool, np.bool_)) or not isinstance(v, Integral) or not 1 <= v <= 5 for v in values):
            raise ValueError("Complete integer scores 1–5 required")
    n = len(left)
    counts = np.zeros((5, 5), dtype=int)
    for a, b in zip(left, right):
        counts[a - 1, b - 1] += 1
    expected = np.outer(counts.sum(axis=1), counts.sum(axis=0)) / n**2 if n else np.zeros((5, 5))
    observed_d = float((WEIGHTS * counts).sum() / n) if n else None
    expected_d = float((WEIGHTS * expected).sum()) if n else None
    reason = "no_valid_pairs" if not n else "zero_expected_disagreement" if expected_d == 0 else None
    return {"n_pairs": n, "exact_agreement": float(np.trace(counts) / n) if n else None,
        "mae": float(np.mean(np.abs(np.array(left) - np.array(right)))) if n else None,
        "pearson": pearson_corr(left, right) if n else None,
        "spearman": spearman_corr(left, right) if n else None,
        "quadratic_kappa": None if reason else 1 - observed_d / expected_d,
        "kappa_reason": reason, "observed_disagreement": observed_d,
        "expected_disagreement": expected_d, "confusion": counts.tolist(),
        "expected_proportions": expected.tolist(),
        "left_margin_counts": counts.sum(axis=1).tolist(),
        "right_margin_counts": counts.sum(axis=0).tolist()}


def analyze(left, right):
    paired = pair_scores(left, right)
    results = []
    for identity, group in paired.groupby(GROUPS, sort=True):
        valid = group["left"].notna() & group["right"].notna()
        selected = group.loc[valid]
        results.append({**dict(zip(GROUPS, identity)), "synthetic": True,
            "n_union_keys": len(group), "n_present_both": int(group["_merge"].eq("both").sum()),
            "n_missing_left": int(group["left"].isna().sum()),
            "n_missing_right": int(group["right"].isna().sum()),
            "n_invalid_pairs_missing": int((~valid).sum()),
            **ordinal_metrics(selected["left"].tolist(), selected["right"].tolist())})
    return results


def run_example():
    left, right = build_fixture()
    canonical = json.dumps([left.to_dict("records"), right.to_dict("records")], sort_keys=True, allow_nan=False)
    return {"provenance": "synthetic-authored-AP511; deterministic, no RNG",
        "fixture_sha256": hashlib.sha256(canonical.encode()).hexdigest(),
        "selection_review_status": "not_reviewed", "live_calls": 0, "human_review_count": 0,
        "labels": LABELS, "disagreement_weights": WEIGHTS.tolist(),
        "results": analyze(left, right)}


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, allow_nan=False, indent=2))
