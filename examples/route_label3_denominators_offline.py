"""Synthetic denominator integration; no datasets, model calls or file writes.

Run from the repository root with:
    .venv/bin/python -m examples.route_label3_denominators_offline
"""
from __future__ import annotations

import json
from typing import Any, Mapping, Sequence

import pandas as pd

from eval.error_analysis import routing_confusion_matrix, summarize_route_errors


ROUTES = ("exact", "under_route", "over_route", "unsolvable_label3")


def synthetic_fixture() -> list[dict[str, Any]]:
    """Each of the 12 cells once, plus one under-route and three unknowns.

    Non-monotonic correctness is intentional: label 0 can have a wrong higher
    tier. Reference routing labels are not substituted for chosen correctness.
    """
    vectors = {0: (True, False, False), 1: (False, True, False),
               2: (False, False, True), 3: (False, False, False)}
    rows = []
    for tier, source in enumerate(("A", "B", None)):
        for label in range(4):
            rows.append({
                "id": f"synthetic-{tier}-{label}", "source": source,
                "predicted_tier": tier, "label": label,
                **dict(zip(("correct_local", "correct_flash", "correct_pro"),
                           vectors[label])),
            })
    rows.append({**rows[2], "id": "synthetic-extra-under"})
    rows.extend([
        {"id": "synthetic-missing-label", "source": "A", "predicted_tier": 0},
        {"id": "synthetic-invalid-tier", "source": "B", "predicted_tier": 3, "label": 3},
        {"id": "synthetic-missing-tier", "source": "unknown", "label": 1},
    ])
    return rows


def _fraction(numerator: int, denominator: int) -> dict[str, Any]:
    return {"numerator": numerator, "denominator": denominator,
            "rate": numerator / denominator if denominator else None}


def analyze_scope(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Keep production metrics intact; add explicitly named display fractions.

    Conditional solvable rates are an example-only view, never replacements for
    production *_rate. Grouping (including missing sources) is production's.
    """
    confusion = routing_confusion_matrix(rows)
    summary = summarize_route_errors(rows)
    views = []
    groups = [("overall", None, summary["overall"])] + [
        ("source", record["source"], record)
        for record in summary["by_source"].to_dict(orient="records")
    ]
    for scope, source, counts in groups:
        valid = counts["n_valid"]
        solvable = valid - counts["unsolvable_label3"]
        views.append({
            "scope": scope, "source": source,
            "coverage": _fraction(valid, counts["n_total"]),
            "all_valid_pairs": {route: _fraction(counts[route], valid) for route in ROUTES},
            "conditional_solvable_pairs": {
                route: _fraction(counts[route], solvable)
                for route in ("exact", "under_route", "over_route")
            },
        })
    return {"confusion": confusion, "production_summary": summary,
            "example_denominators": views}


def _json_scope(result: dict[str, Any]) -> dict[str, Any]:
    confusion = result["confusion"]
    matrix: pd.DataFrame = confusion["matrix"]
    summary = result["production_summary"]
    return {
        "confusion": {**{k: v for k, v in confusion.items() if k != "matrix"},
                      "predicted_tiers": matrix.index.tolist(),
                      "true_labels": matrix.columns.tolist(),
                      "matrix": matrix.values.tolist()},
        "production_summary": {"overall": summary["overall"],
                               "by_source": summary["by_source"].to_dict(orient="records")},
        "example_denominators": result["example_denominators"],
    }


def run_example() -> dict[str, Any]:
    rows = synthetic_fixture()
    # These subsets are determined by fixture construction, not a new classifier.
    solvable, label3, unknown = rows[:3] + rows[4:7] + rows[8:11] + rows[12:13], [
        rows[3], rows[7], rows[11]
    ], rows[13:]
    scopes = {"full": rows, "solvable": solvable,
              "solvable_plus_unknown": solvable + unknown,
              "solvable_plus_label3": solvable + label3,
              "empty": [], "only_unknown": unknown, "only_label3": label3}
    return {"synthetic": True, "real_test_evidence": False, "fixture": rows,
            "scopes": {name: _json_scope(analyze_scope(group)) for name, group in scopes.items()}}


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
