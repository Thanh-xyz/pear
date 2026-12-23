"""Exact integer synthetic label-mix control; no fitting, I/O or network.

Run: .venv/bin/python -m examples.route_class_mix_control_offline
"""
from __future__ import annotations

import hashlib
import json

import pandas as pd

from eval.error_analysis import routing_confusion_matrix, summarize_route_errors

SEED = 458  # Fixture is enumerated, not sampled; seed documents the scenario.
REFERENCE = (1 / 3, 1 / 3, 1 / 3)  # Locked a priori, not estimated from either set.
BASE = ((8, 1, 1), (2, 6, 2), (4, 3, 3))  # true label × predicted tier
ROUTES = ("exact", "under_route", "over_route")


def make_population(name: str, multipliers: tuple[int, int, int], *, changed=False):
    """Enumerate fixed conditional counts; optional behavior intervention in label 1."""
    rows = []
    for label, multiplier in enumerate(multipliers):
        counts = (2, 5, 3) if changed and label == 1 else BASE[label]
        for tier, count in enumerate(counts):
            for _ in range(count * multiplier):
                rows.append({"id": f"{name}-{len(rows):04d}", "label": label,
                             "predicted_tier": tier, "source": "synthetic_fixed",
                             "review_status": "not_reviewed"})
    for tier in (0, 0, 1, 2, 2):
        rows.append({"id": f"{name}-label3-{len(rows)}", "label": 3,
                     "predicted_tier": tier, "review_status": "not_reviewed"})
    rows.extend([
        {"id": f"{name}-missing-label", "label": None, "predicted_tier": 0,
         "review_status": "not_reviewed"},
        {"id": f"{name}-missing-prediction", "label": 1, "predicted_tier": None,
         "review_status": "not_reviewed"},
    ])
    return rows


def analyze_population(rows):
    """Supplement existing rates without changing their all-valid denominator.

    Conditional matrix normalizes C[pred,true] by each true-label column.
    A missing positive-reference class invalidates the standardized result:
    no silent support dropping or weight renormalization.
    """
    confusion = routing_confusion_matrix(rows)
    matrix = confusion["matrix"]
    totals = [int(matrix[label].sum()) for label in range(4)]
    conditional = [
        [int(matrix.loc[tier, label]) / totals[label] if totals[label] else None
         for label in range(4)] for tier in range(3)
    ]
    production = summarize_route_errors(rows)["overall"]
    per_class = []
    for label in range(3):
        summary = summarize_route_errors([r for r in rows if r.get("label") == label])["overall"]
        per_class.append({"true_label": label, "denominator_valid_pairs": summary["n_valid"],
                          **{route: summary[f"{route}_rate"] for route in ROUTES}})
    solvable_n = sum(totals[:3])
    standardized = {
        route: sum(REFERENCE[label] * per_class[label][route] for label in range(3))
        if all(totals[label] for label in range(3)) else None for route in ROUTES
    }
    payload = json.dumps(rows, sort_keys=True, ensure_ascii=False, allow_nan=False)
    return {
        "sha256": hashlib.sha256(payload.encode()).hexdigest(),
        "n_total": len(rows), "n_valid": confusion["n_valid"],
        "n_unknown_excluded": confusion["n_excluded_unknown"],
        "label3_valid_pairs": totals[3],
        "missing_label_rows": sum(r.get("label") is None for r in rows),
        "missing_prediction_rows": sum(r.get("predicted_tier") is None for r in rows),
        "predicted_tier_axis": [0, 1, 2], "true_label_axis": [0, 1, 2, 3],
        "confusion_counts": matrix.values.tolist(),
        "true_label_valid_denominators": totals,
        "conditional_predicted_given_true": conditional,
        "per_solvable_class": per_class,
        "production_all_valid_rates": {r: production[f"{r}_rate"]
                                       for r in (*ROUTES, "unsolvable_label3")},
        "pooled_solvable_denominator": solvable_n,
        "pooled_solvable_rates": {r: production[r] / solvable_n if solvable_n else None
                                  for r in ROUTES},
        "standardized_solvable_rates": standardized,
        "standardization_status": "ok" if all(totals[:3]) else "undefined_missing_class",
    }


def run_example():
    a = make_population("A", (7, 2, 1))
    b = make_population("B", (1, 2, 7))
    changed = make_population("B_changed", (1, 2, 7), changed=True)
    absent = [r for r in b if r.get("label") != 2]
    return {"synthetic_only": True, "real_test_evidence": False, "seed": SEED,
            "reference_solvable_label_weights": list(REFERENCE),
            "reference_locked_before_analysis": True, "review_status": "not_reviewed",
            "populations": {name: analyze_population(rows) for name, rows in
                            (("A", a), ("B", b), ("B_changed", changed),
                             ("absent_label2", absent), ("empty", []))}}


def tables(result):
    """Compact notebook/CLI tables, with units and denominators in columns."""
    records = []
    for name, pop in result["populations"].items():
        for view in ("production_all_valid_rates", "pooled_solvable_rates",
                     "standardized_solvable_rates"):
            for route in ROUTES:
                records.append({"population": name, "view": view, "route": route,
                                "rate_fraction": pop[view][route],
                                "denominator": (pop["n_valid"] if view == "production_all_valid_rates"
                                                else pop["pooled_solvable_denominator"]
                                                if view == "pooled_solvable_rates"
                                                else "fixed label weights 1/3 each")})
    return pd.DataFrame(records)


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
