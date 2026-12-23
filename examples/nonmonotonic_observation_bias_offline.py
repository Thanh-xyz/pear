"""Synthetic negative control: observation policy is not model correctness.

Run from the repository root with ``.venv/bin/python -m
examples.nonmonotonic_observation_bias_offline``. No files or APIs are read.
"""
from __future__ import annotations

import copy
import json

from eval.error_analysis import analyze_non_monotonicity
from eval.nonmonotonic_review import PAIRS, build_review_packet, payload_hash


TIERS = ("local", "flash", "pro")
# Locked, exhaustive binary truth table, not sampled or fit to real data.
ORACLE = (
    ("syn-001", True, True, True),
    ("syn-002", True, True, False),
    ("syn-003", True, False, True),
    ("syn-004", True, False, False),
    ("syn-005", False, True, True),
    ("syn-006", False, True, False),
    ("syn-007", False, False, True),
    ("syn-008", False, False, False),
)


def fixture_rows():
    """Return fresh rows; routing metadata intentionally has no evidential role."""
    return [dict(id=identity, source="synthetic", label=3, predicted_tier=2,
                 **{f"correct_{tier}": value for tier, value in zip(TIERS, values)})
            for identity, *values in ORACLE]


def observation_masks():
    """Freeze masks before counterfactual changes to hidden oracle cells.

    Cascade uses an idealized cheap-correct stopping rule, not a claim that a
    deployed router knows correctness. Pro is called only after two failures.
    """
    rows = fixture_rows()
    return {
        "complete": {r["id"]: [True, True, True] for r in rows},
        "cascade": {r["id"]: [True, not r["correct_local"],
                                not r["correct_local"] and not r["correct_flash"]]
                    for r in rows},
        "no_pro": {r["id"]: [True, True, False] for r in rows},
    }


def observe(oracle, mask):
    """Project first: no hidden correctness or oracle row is sent to helpers."""
    rows = copy.deepcopy(oracle)
    for row in rows:
        for tier, visible in zip(TIERS, mask[row["id"]]):
            row[f"status_{tier}"] = "observed" if visible else "skipped_cascade"
            if not visible:
                row[f"correct_{tier}"] = None
    return rows


def evaluate_observed(rows):
    """Call both production helpers independently on the observed table."""
    analysis = analyze_non_monotonicity(rows)
    packet = build_review_packet(rows)
    summary = {"n_rows": analysis["n_rows"], "overall": analysis["overall"],
               "by_source": analysis["by_source"].to_dict("records")}
    if packet["summary"] != summary:
        raise AssertionError("analysis and packet disagree")
    return {"analysis": summary, "packet": packet}


def run_example():
    oracle, masks = fixture_rows(), observation_masks()
    results = {name: evaluate_observed(observe(oracle, mask))
               for name, mask in masks.items()}
    alternate = copy.deepcopy(oracle)
    for row in alternate:
        for tier, visible in zip(TIERS, masks["cascade"][row["id"]]):
            if not visible:
                row[f"correct_{tier}"] = True
    alternative_observed = evaluate_observed(observe(alternate, masks["cascade"]))
    return {
        "synthetic_only": True,
        "fixture_hash": payload_hash({"oracle": oracle, "masks": masks}),
        "oracle": oracle, "masks": masks, "results": results,
        "hidden_oracle_control": {
            "alternate_oracle": alternate,
            "same_observed_result_and_packet": alternative_observed == results["cascade"],
            "alternate_full_scope": evaluate_observed(observe(alternate, masks["complete"]))["analysis"],
        },
        "pair_order": [list(pair) for pair in PAIRS],
        "limitations": "Descriptive synthetic control only; no real-model rate or held-out inference.",
    }


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
