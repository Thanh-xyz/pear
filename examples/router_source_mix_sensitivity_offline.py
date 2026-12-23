"""Synthetic descriptive source-mix sensitivity; no training, sampling or API.

Run from repository root: .venv/bin/python -m examples.router_source_mix_sensitivity_offline
"""
from __future__ import annotations

import json
import math
from numbers import Real
from typing import Mapping

import numpy as np
import pandas as pd

from eval.error_analysis import LABELS, TIERS, _valid_code
from eval.route_error_impact import summarize_route_error_impact

# Locked before analysis: these are scenarios, NOT deployment estimates.
SOURCE_MIXES = {
    "equal": {"synthetic_A": 1, "synthetic_B": 1, "synthetic_C": 1},
    "A_heavy": {"synthetic_A": 8, "synthetic_B": 1, "synthetic_C": 1},
    "B_heavy": {"synthetic_A": 1, "synthetic_B": 8, "synthetic_C": 1},
}
ROUTES = ("exact", "under_route", "over_route", "unsolvable_label3")


def make_fixture() -> pd.DataFrame:
    """Same cases, tier correctness and labels for both frozen routers.

    IDs/gold and mathematical text stay strings. Numeric label is only the
    synthetic routing code required by the existing diagnostic API.
    """
    rows = []
    for source, size, under_a, under_b in (
        ("synthetic_A", 10, 1, 6),
        ("synthetic_B", 20, 14, 4),
        ("synthetic_C", 10, 3, 3),
    ):
        for i in range(size + 2):
            unknown_label = i == size
            unknown_prediction = i == size + 1
            label = None if unknown_label else (3 if i == size - 1 else 1)
            for router, under in (("router_A", under_a), ("router_B", under_b)):
                pred = None if unknown_prediction else (0 if i < under else 1)
                if i == size - 2:
                    pred = 2
                rows.append({
                    "id": f"{source}-{i:03d}", "source": source,
                    "question": r"Synthetic: $x^2 + \\alpha$", "gold": "x² + α",
                    "router": router, "label": label, "predicted_tier": pred,
                    "correct_local": None if i % 3 == 0 else i % 2 == 0,
                    "correct_flash": i % 2 == 0, "correct_pro": i % 4 != 0,
                    "review_status": "not_reviewed",
                })
    return pd.DataFrame(rows, dtype=object)


def normalize_weights(weights: Mapping[str, float]) -> dict[str, float]:
    """Normalize without overflowing even when finite inputs sum above float max."""
    if not weights or any(
        not isinstance(key, str) or not key or isinstance(value, (bool, np.bool_))
        or not isinstance(value, Real) or not math.isfinite(value) or value < 0
        for key, value in weights.items()
    ):
        raise ValueError("Weights require source names and finite nonnegative real values")
    scale = max(weights.values())
    if scale <= 0:
        raise ValueError("Weights must have positive total")
    scaled = {key: float(value / scale) for key, value in sorted(weights.items())}
    total = math.fsum(scaled.values())
    return {key: value / total for key, value in scaled.items()}


def analyze_source_mix(rows: pd.DataFrame, weights: Mapping[str, float]) -> dict:
    """Analyze ONE router, preserving all observations and original pooled counts.

    Mix weights refer to valid routing-pair source composition. Correctness
    coverage is conditional on route, not evidence inferred from route labels.
    Missing positive-weight strata invalidate the standardized rates globally;
    no dropping/re-normalizing supported sources is allowed.
    """
    # Validate first, then determine support from original, pre-division values,
    # not normalized values: a tiny positive weight can normalize to zero.
    normalized = normalize_weights(weights)
    positive_sources = sorted(s for s, w in weights.items() if w > 0)
    required = {"source", "label", "predicted_tier"}
    if not required.issubset(rows.columns):
        raise ValueError(f"Missing columns: {sorted(required - set(rows.columns))}")
    if rows["source"].map(lambda x: not isinstance(x, str) or not x).any():
        raise ValueError("Sources must be nonempty strings")
    if "router" in rows and rows["router"].nunique(dropna=False) > 1:
        raise ValueError("Analyze one router at a time")
    impact = summarize_route_error_impact(rows)
    by_source = impact["by_source"].sort_values("source").reset_index(drop=True)

    def unknown_counts(group):
        return {
            "unknown_label_count": sum(not _valid_code(v, LABELS) for v in group["label"]),
            "unknown_prediction_count": sum(not _valid_code(v, TIERS) for v in group["predicted_tier"]),
        }

    pooled = {**impact["overall"], **unknown_counts(rows)}
    for index, record in by_source.iterrows():
        group = rows.loc[rows["source"] == record["source"]]
        for key, value in unknown_counts(group).items():
            by_source.at[index, key] = value
    source_counts = by_source.set_index("source").to_dict(orient="index")
    missing = [s for s in positive_sources
               if s not in source_counts or not source_counts[s]["n_valid"]]
    standardized = {}
    for route in ROUTES:
        rate_key = f"{route}_rate"
        coverage_key = f"{route}_correctness_coverage"
        if missing:
            standardized.update({rate_key: None, coverage_key: None})
            continue
        active = [(w, source_counts[s]) for s, w in normalized.items() if w > 0]
        mass = math.fsum(w * counts[route] / counts["n_valid"] for w, counts in active)
        known_mass = math.fsum(
            w * counts[f"{route}_correctness_known_count"] / counts["n_valid"]
            for w, counts in active
        )
        standardized[rate_key] = mass
        standardized[coverage_key] = known_mass / mass if mass else None
    return {
        "pooled": pooled, "by_source": by_source,
        "normalized_weights": normalized, "missing_positive_weight_sources": missing,
        "status": "not_computable" if missing else "ok",
        "standardized": standardized,
    }


def run_example() -> dict:
    rows = make_fixture()
    reports = {}
    for router, group in rows.groupby("router", sort=True):
        reports[router] = {}
        for name, weights in SOURCE_MIXES.items():
            result = analyze_source_mix(group, weights)
            result["by_source"] = result["by_source"].to_dict(orient="records")
            reports[router][name] = result
    return {"synthetic_only": True, "descriptive_only": True,
            "n_unique_cases": rows["id"].nunique(), "n_observation_rows": len(rows),
            "n_human_reviewed": 0, "reports": reports}


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
