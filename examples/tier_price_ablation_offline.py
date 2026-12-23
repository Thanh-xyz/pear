"""Synthetic Week 7 method check; run with python -m examples.tier_price_ablation_offline."""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd

from eval.ablation import run_price_sensitivity_ablation, run_tier_count_ablation

SEED = 42
THRESHOLDS = (0.0, 0.5, 0.7, 1.0)
MULTIPLIERS = (1.0, 0.5)
TARGET_RATIO = 0.95


def build_fixture():
    """Fixed, hand-authored fixture (no RNG, fitting, real labels, or test split)."""
    train = pd.DataFrame({
        "id": ["synthetic-train-0", "synthetic-train-1"],
        "group_id": ["train-group-0", "train-group-1"],
        "split": ["train", "train"],
        "source": ["synthetic", "synthetic"],
    })
    val = pd.DataFrame({
        "id": [f"synthetic-val-{i}" for i in range(4)],
        "group_id": [f"val-group-{i}" for i in range(4)],
        "split": ["val"] * 4,
        "source": ["synthetic"] * 4,
        "correct_local": [True, True, False, False],
        "correct_flash": [True] * 4,
        "correct_pro": [True] * 4,
        "cost_local": [0.0] * 4,
        "cost_flash": [3.0] * 4,
        "cost_pro": [4.0] * 4,
    }).astype(object)
    scores = np.array([[0.8, 0.6, 0.9], [0.8, 0.6, 0.9],
                       [0.1, 0.6, 0.9], [0.1, 0.6, 0.9]])
    assert set(train.group_id).isdisjoint(val.group_id)
    return train, val, scores


def _records(frame):
    # pandas emits JSON null for helper None; never turn undefined into zero.
    return json.loads(frame.to_json(orient="records", double_precision=15))


def run_example():
    """Call existing helpers on synthetic val only; return a JSON-safe report."""
    train, val, scores = build_fixture()
    fixture = {"train": train.to_dict("records"), "val": val.to_dict("records"),
               "scores": scores.tolist()}
    canonical = json.dumps(fixture, sort_keys=True, separators=(",", ":"), allow_nan=False)

    def prices(frame, thresholds=THRESHOLDS):
        return _records(run_price_sensitivity_ablation(
            frame, scores, thresholds=thresholds,
            pro_price_multipliers=MULTIPLIERS, target_accuracy_ratio=TARGET_RATIO))

    tiers = run_tier_count_ablation(val, scores, thresholds=THRESHOLDS)
    unknown = val.copy()
    unknown.loc[0, "cost_local"] = "unknown"
    unknown_pro = val.copy()
    unknown_pro.loc[0, "cost_pro"] = None
    zero = val.copy()
    zero[["cost_local", "cost_flash", "cost_pro"]] = 0.0
    zero_tiers = run_tier_count_ablation(zero, scores, thresholds=THRESHOLDS)
    return {
        "label": "synthetic_offline_method_check_not_research_results",
        "seed": SEED,
        "fixture_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "fixture": fixture,
        "selection_split": "val",
        "training": "not_performed; train rows demonstrate disjoint groups only",
        "thresholds": list(THRESHOLDS),
        "pro_price_multipliers": list(MULTIPLIERS),
        "target_accuracy_ratio": TARGET_RATIO,
        "cost_semantics": "synthetic USD per selected tier, not cumulative cascade or provider prices",
        "tier_count": {name: _records(frame) for name, frame in tiers.items()},
        "price_sensitivity": prices(val),
        "edge_cases": {
            "unknown_selected_local_cost": prices(unknown),
            "unknown_pro_baseline_cost": prices(unknown_pro),
            "infeasible_grid_local_only": prices(val, thresholds=(0.0,)),
            "zero_cost_price": prices(zero),
            "zero_cost_comparison": _records(zero_tiers["comparison"]),
        },
    }


def main():
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
