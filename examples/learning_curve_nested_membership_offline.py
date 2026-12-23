"""AP349: synthetic nested versus independently sampled learning curves."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd

from eval.ablation import run_train_size_ablation
from examples.learning_curve_seed_sensitivity_offline import FixedRouter, network_blocked
from examples.train_size_learned_offline import (
    FRACTIONS, TIERS, build_fixture as base_fixture, features, validate_scope,
)
from examples.train_size_manifest_offline import canonical_json, content_hash

SAMPLING_SEED = 42
REMOVAL_GROUP_SCALE = 8.0  # Locked synthetic leverage, never tuned on real data.


def schedules(groups):
    """Independent RNG streams per level, not prefixes of fresh permutations."""
    groups = sorted(groups)
    order = np.random.default_rng(SAMPLING_SEED).permutation(groups)
    independent = np.random.SeedSequence(SAMPLING_SEED).spawn(len(FRACTIONS))
    return {
        "nested": [sorted(order[:math.ceil(f * len(groups))].tolist()) for f in FRACTIONS],
        "independent": [sorted(np.random.default_rng(seed).choice(
            groups, size=math.ceil(f * len(groups)), replace=False).tolist())
            for f, seed in zip(FRACTIONS, independent, strict=True)],
    }


def build_fixture():
    """Adversarial, predeclared group regimes; not a representative data model.

    First five nested and first two independent groups follow evaluation's rule;
    others reverse it. Groups removed at the first independent transition have
    coordinates scaled by eight: their aligned signal dominates the union's
    feature/target covariance, but disappears entirely in the next subset.
    No evaluation score is used to select the fixture or sampling schedule.
    """
    train, evaluation = base_fixture(42)
    plans = schedules(train.group_id.unique())
    aligned = set(plans["nested"][1]) | set(plans["independent"][0])
    for tier in TIERS:
        mask = ~train.group_id.isin(aligned)
        train.loc[mask, f"correct_{tier}"] = ~train.loc[mask, f"correct_{tier}"]
    # Equal row counts alone left the union and next fit with the same ranking
    # (hence identical AUC). Predeclare a high-leverage removed regime instead;
    # do not select seeds, scores, or evaluator thresholds to find a witness.
    removed = set(plans["independent"][0]) - set(plans["independent"][1])
    train["coordinate_scale"] = np.where(
        train.group_id.isin(removed), REMOVAL_GROUP_SCALE, 1.0)
    for index in train.index[train.group_id.isin(removed)]:
        x, y, z = features([train.at[index, "question"]])[0] * REMOVAL_GROUP_SCALE
        prefix = train.at[index, "question"].rsplit("x=", 1)[0]
        train.at[index, "question"] = f"{prefix}x={x:.6f} y={y:.6f} z={z:.6f}"
    evaluation["coordinate_scale"] = 1.0
    for frame in (train, evaluation):
        frame["review_status"] = "not_reviewed"
    train["regime"] = np.where(train.group_id.isin(aligned), "aligned", "reversed")
    evaluation["regime"] = "aligned"
    return train, evaluation


def membership_delta(before, after):
    result = {}
    for field, key in (("group_ids", "groups"), ("ids", "ids")):
        left, right = set(before[field]), set(after[field])
        for name, values in (("retained", left & right), ("added", right - left),
                             ("dropped", left - right)):
            result[f"{name}_{key}"] = sorted(values)
            result[f"n_{name}_{key}"] = len(values)
    return result


def run_example(output_dir=None):
    with network_blocked():
        train, evaluation = build_fixture()
        validate_scope(train, evaluation)
        fixture = {"train": train.to_dict("records"),
                   "evaluation": evaluation.to_dict("records")}
        evaluation_hash = content_hash(fixture["evaluation"])
        manifests, metrics, transitions, witnesses = [], [], [], []

        def fit(groups, schedule, fraction):
            subset = train.loc[train.group_id.isin(groups)].copy()
            captures = []
            table = run_train_size_ablation(
                subset, evaluation, lambda: FixedRouter(captures), fractions=(1.0,), seed=42)
            record = table.to_dict("records")[0]
            record.update(schedule=schedule, fraction=fraction)
            capture = {**captures[0], "schedule": schedule, "fraction": fraction,
                       "n_train_groups": len(groups), "n_train_rows": len(subset),
                       "evaluation_ids": evaluation.id.tolist(),
                       "evaluation_input_sha256": evaluation_hash}
            manifests.append(capture)
            metrics.append(record)
            return capture, record

        for name, levels in schedules(train.group_id.unique()).items():
            fitted = [fit(groups, name, fraction)
                      for groups, fraction in zip(levels, FRACTIONS, strict=True)]
            for index in range(1, len(fitted)):
                before, prev_score = fitted[index - 1]
                after, next_score = fitted[index]
                delta = membership_delta(before, after)
                transitions.append({"schedule": name, "from_fraction": FRACTIONS[index - 1],
                                    "to_fraction": FRACTIONS[index], **delta})
                if name == "independent":
                    union, union_score = fit(sorted(set(before["group_ids"]) |
                                                   set(after["group_ids"])),
                                             "independent_union_control", FRACTIONS[index])
                    for metric in ("local_auc", "flash_auc", "pro_auc", "apgr"):
                        a, b, u = prev_score[metric], next_score[metric], union_score[metric]
                        witnesses.append({
                            "from_fraction": FRACTIONS[index - 1], "to_fraction": FRACTIONS[index],
                            "metric": metric, "previous": a, "next": b, "union": u,
                            "observed_delta": b - a, "addition_only_delta": u - a,
                            "removal_delta": b - u,
                            "dropped_groups": delta["dropped_groups"],
                            "union_fit_input_sha256": union["fit_input_sha256"],
                            "composition_effect_witness": bool(delta["dropped_groups"] and
                                                                 abs(b - u) > 1e-8),
                        })
        report = {
            "task_id": "AP349", "schema_version": 1, "synthetic_only": True,
            "review_status": "not_reviewed", "sampling_seed": SAMPLING_SEED,
            "classifier_seed": 42, "fractions": list(FRACTIONS),
            "fixture": fixture, "fixture_sha256": content_hash(fixture),
            "evaluation_input_sha256": evaluation_hash,
            "manifests": manifests, "metrics": metrics, "transitions": transitions,
            "witnesses": witnesses, "router_fit_count": len(manifests),
            "binary_head_fit_count": 3 * len(manifests),
            "metric_evaluator": "unchanged eval.ablation default; threshold grid 0..1 step .05",
            "cost_basis": "illustrative synthetic units, not provider prices",
            "api_usage_tokens": None, "billed_cost_usd": None,
            "warning": "Design control only: neither monotonicity nor sufficient real labels is established.",
        }
        payload = canonical_json(report) + "\n"
        if output_dir is not None:
            directory = Path(output_dir)
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "replay.json").write_text(payload, encoding="utf-8")
            for name in ("metrics", "transitions", "witnesses"):
                pd.DataFrame(report[name]).to_csv(directory / f"{name}.csv", index=False)
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    report = run_example(args.output_dir)
    print(canonical_json({"fixture_sha256": report["fixture_sha256"],
                          "router_fit_count": report["router_fit_count"],
                          "composition_witnesses": sum(w["composition_effect_witness"]
                                                       for w in report["witnesses"])}))


if __name__ == "__main__":
    main()
