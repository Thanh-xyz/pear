"""Offline paired, ID-weighted deltas with whole-group percentile bootstrap.

No runner or model client is imported. Inputs are records (or pandas DataFrames).
Missingness is complete-case *per metric*, not imputed as failure/free inference.
"""
from collections.abc import Mapping
import math
from numbers import Real

import numpy as np
import pandas as pd


def _missing(value):
    return value is None or value is pd.NA or (
        isinstance(value, Real) and not isinstance(value, (bool, np.bool_))
        and math.isnan(value)
    )


def _value(value, *, boolean=False):
    if _missing(value):
        return None
    if boolean:
        if isinstance(value, (bool, np.bool_)):
            return float(value)
        raise ValueError("correct must be boolean or missing")
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError("cost_usd must be finite nonnegative numeric or missing")
    try:
        if math.isfinite(value) and value >= 0:
            return float(value)
    except (OverflowError, TypeError, ValueError):
        pass
    raise ValueError("cost_usd must be finite nonnegative numeric or missing")


def _index(records):
    if isinstance(records, pd.DataFrame):
        if not records.columns.is_unique:
            raise ValueError("DataFrame columns must be unique; duplicate column names are not allowed")
        records = records.to_dict("records")
    indexed = {}
    for row in records:
        if not isinstance(row, Mapping):
            raise ValueError("each record must be a mapping")
        identity, group = row.get("id"), row.get("group")
        if not isinstance(identity, str) or not identity.strip():
            raise ValueError("id must be a nonempty string")
        if identity in indexed:
            raise ValueError(f"duplicate id: {identity}")
        if not isinstance(group, str) or not group.strip():
            raise ValueError("group must be a nonempty string on every record")
        correct = _value(row.get("correct"), boolean=True)
        cost = _value(row.get("cost_usd"))
        answer = row.get("answer_text")
        if not _missing(answer) and not isinstance(answer, str):
            raise ValueError("answer_text must be string or missing")
        error = row.get("error")
        failed = (not _missing(error) and bool(error)) or (
            "answer_text" in row and (_missing(answer) or not answer.strip())
        )
        indexed[identity] = {"group": group, "accuracy": None if failed else correct,
                             "cost": cost}
    return indexed


def _metric(left, right, paired, key, n_bootstrap, seed):
    eligible = [i for i in paired if left[i][key] is not None and right[i][key] is not None]
    groups = {}
    for identity in eligible:
        groups.setdefault(left[identity]["group"], []).append(
            right[identity][key] - left[identity][key])
    # Group order and member order are canonical, independent of input row order.
    clusters = [groups[g] for g in sorted(groups)]
    delta = low = high = None
    if eligible:
        delta = math.fsum(v / len(eligible) for cluster in clusters for v in cluster)
        rng = np.random.default_rng(seed)
        draws = []
        for _ in range(n_bootstrap):
            chosen = rng.integers(0, len(clusters), size=len(clusters))
            count = sum(len(clusters[j]) for j in chosen)
            draws.append(math.fsum(v / count for j in chosen for v in clusters[j]))
        low, high = map(float, np.quantile(draws, [.025, .975]))
    return {
        "delta": delta, "ci95_low": low, "ci95_high": high,
        "unit": "accuracy fraction" if key == "accuracy" else "USD per ID",
        "estimand": "ID-weighted mean(right - left) over metric-complete paired IDs",
        "n_left_known": sum(row[key] is not None for row in left.values()),
        "n_right_known": sum(row[key] is not None for row in right.values()),
        "n_eligible_pairs": len(eligible), "n_eligible_groups": len(groups),
        "coverage_of_paired": len(eligible) / len(paired) if paired else None,
        "coverage_of_union": len(eligible) / len(left.keys() | right.keys()) if left or right else None,
        "eligible_ids": eligible,
    }


def compare_paired_benchmarks(left, right, *, n_bootstrap=1000, seed=42):
    """Compare right minus left; sample G eligible groups G times with replacement.

    Every sampled group contributes all of its metric-complete paired members;
    repeated groups repeat all members. The replicate is a ratio of summed ID
    deltas to sampled ID count, NOT an equal-weight mean of group means. Separate
    complete-case populations are used for accuracy and cost. Cost is mean USD
    per eligible ID, not total spend or extrapolated missing spend. CI is null
    for no eligible IDs; one group yields a degenerate CI, not evidence of
    population certainty. Groups must be externally supplied independent units.
    """
    if type(n_bootstrap) is not int or n_bootstrap < 1:
        raise ValueError("n_bootstrap must be a positive integer")
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    left, right = _index(left), _index(right)
    paired = sorted(left.keys() & right.keys())
    for identity in paired:
        if left[identity]["group"] != right[identity]["group"]:
            raise ValueError(f"conflicting group for id: {identity}")
    return {
        "delta_direction": "right - left", "seed": seed, "n_bootstrap": n_bootstrap,
        "bootstrap": "metric-complete cluster percentile, 95%",
        "n_left": len(left), "n_right": len(right), "n_paired": len(paired),
        "n_left_only": len(left.keys() - right.keys()),
        "n_right_only": len(right.keys() - left.keys()),
        "left_only_ids": sorted(left.keys() - right.keys()),
        "right_only_ids": sorted(right.keys() - left.keys()),
        "n_groups": len({left[i]["group"] for i in paired}),
        "manifest": [{"id": i, "group": left[i]["group"]} for i in paired],
        "accuracy": _metric(left, right, paired, "accuracy", n_bootstrap, seed),
        "cost": _metric(left, right, paired, "cost", n_bootstrap, seed),
    }
