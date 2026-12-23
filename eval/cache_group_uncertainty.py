"""Whole-original-question bootstrap of frozen cache outcomes, never theta tuning."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
import math
from numbers import Real
import random
from typing import Any

import numpy as np
import pandas as pd


def bootstrap_cache_groups(
    records: Sequence[Mapping[str, Any]] | pd.DataFrame, *, theta: float,
    n_bootstrap: int = 2000, seed: int = 42,
) -> dict[str, Any]:
    """Bootstrap explicit groups with replacement, preserving pair multiplicity.

    Required columns: id, group_id, theta, hit, is_paraphrase, entry_correct.
    entry_correct means a paraphrase hit to its normalized target base, NOT
    answer equivalence. All hits require a boolean grade; misses require null.
    Supply ONE fixed split/cache policy/encoder/configuration per invocation.
    Rows at another theta are rejected, not silently selected or optimized.
    """
    def valid_theta(value):
        return (not isinstance(value, (bool, np.bool_)) and isinstance(value, Real)
                and math.isfinite(float(value)) and 0 <= value <= 1)

    if not valid_theta(theta):
        raise ValueError("theta must be finite in [0, 1], not bool")
    if type(n_bootstrap) is not int or n_bootstrap < 1:
        raise ValueError("n_bootstrap must be a positive integer")
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if isinstance(records, pd.DataFrame) and not records.columns.is_unique:
        raise ValueError("DataFrame columns must be unique; duplicate column names are not allowed")
    rows = records.to_dict("records") if isinstance(records, pd.DataFrame) else list(records)
    if not rows:
        raise ValueError("records must not be empty")
    required = {"id", "group_id", "theta", "hit", "is_paraphrase", "entry_correct"}
    seen = set()
    groups = {}
    for row in rows:
        if not isinstance(row, Mapping) or required - row.keys():
            raise ValueError("each row requires id, group_id, theta, hit, is_paraphrase, entry_correct")
        for field in ("id", "group_id"):
            if not isinstance(row[field], str) or not row[field].strip():
                raise ValueError(f"{field} must be an explicit nonempty string")
        if row["id"] in seen:
            raise ValueError("duplicate id: " + row["id"])
        seen.add(row["id"])
        if not valid_theta(row["theta"]) or float(row["theta"]) != float(theta):
            raise ValueError("all rows must have the fixed input theta")
        if type(row["hit"]) is not bool or type(row["is_paraphrase"]) is not bool:
            raise ValueError("hit and is_paraphrase must be boolean")
        correct = row["entry_correct"]
        if row["hit"] and type(correct) is not bool:
            raise ValueError("every hit requires boolean entry_correct; missing grades rejected")
        if not row["hit"] and correct is not None:
            raise ValueError("miss entry_correct must be null")
        if correct is True and not row["is_paraphrase"]:
            raise ValueError("entry_correct requires a paraphrase hit to its target")
        groups.setdefault(row["group_id"], []).append(dict(row))

    # Canonical order makes seed behavior independent of row order.
    group_rows = [sorted(groups[key], key=lambda r: r["id"]) for key in sorted(groups)]

    def counts(sample):
        n = len(sample)
        hits = sum(r["hit"] for r in sample)
        tp = sum(r["entry_correct"] is True for r in sample)
        fp = sum(r["hit"] and not r["is_paraphrase"] for r in sample)
        negatives = sum(not r["is_paraphrase"] for r in sample)
        wrong = sum(r["hit"] and r["is_paraphrase"] and not r["entry_correct"] for r in sample)
        return n, hits, tp, fp, negatives, wrong

    def metrics(sample):
        n, hits, tp, fp, negatives, _ = counts(sample)
        return {"hit_rate": hits / n, "false_hit_rate_all_pairs": fp / n,
                "correct_hit_precision": tp / hits if hits else None,
                "evaluator_false_hit_rate": fp / negatives if negatives else None}

    ordered = [r for group in group_rows for r in group]
    point = metrics(ordered)
    replicates = {key: [] for key in point}
    rng = random.Random(seed)
    for _ in range(n_bootstrap):
        # Do not deduplicate sampled groups: repeated draws carry repeated weight.
        sample = [r for _ in group_rows for r in group_rows[rng.randrange(len(group_rows))]]
        for key, value in metrics(sample).items():
            if value is not None:
                replicates[key].append(value)
    n, hits, tp, fp, negatives, wrong = counts(ordered)
    return {
        "theta": float(theta), "seed": seed, "n_bootstrap": n_bootstrap,
        "n_groups": len(group_rows), "n_pairs": n,
        "counts": {"evaluated_hits": hits, "correct_entry_hits": tp,
                   "false_hits": fp, "wrong_entry_hits": wrong, "n_adversarial": negatives},
        "metrics": {key: {"point_estimate": value,
                           "ci95": np.percentile(replicates[key], [2.5, 97.5]).tolist()
                           if replicates[key] else None,
                           "n_valid_replicates": len(replicates[key])}
                    for key, value in point.items()},
        "definitions": {
            "hit_rate": "evaluated_hits / all pairs",
            "false_hit_rate_all_pairs": "fp / all pairs; fp excludes wrong_entry_hits",
            "evaluator_false_hit_rate": "fp / non-paraphrase pairs, as in cache_eval.py",
            "correct_hit_precision": "tp / evaluated_hits, including wrong_entry_hits in denominator; not legacy precision",
            "resampling": "uniform whole original-question groups with replacement; pair-weighted ratios; 95% percentile CI",
            "missingness": "all hits graded; misses ungraded; undefined replicates omitted per metric and counted",
            "scope": "conditional on frozen theta, configuration and cache outcomes; no cache rebuild or theta tuning",
        },
        "limitations": ["Groups must be independent and representative; shared-cache dependence is not modeled.",
                        "Few groups or rare errors can yield degenerate CI; not a safety guarantee.",
                        "No latency inference, answer-equivalence claim, or replacement for 100 real pairs."],
    }
