"""Synthetic grouped cross-fit diagnostic; no real labels or policy selection."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from eval.plots import compute_reliability_bins
from src.routers.threshold import fit_tier_calibrator

SEED = 348
N_FOLDS = 4
N_BINS = 8
METHOD = "isotonic"  # Locked diagnostic, not chosen by observed metrics.


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def make_fixture(seed=SEED):
    """Lock 24 calibration / 40 confirmation groups before fitting.

    Each group has three distinct IDs sharing score and outcome (clustered
    synthetic replicates). Scores and Bernoulli(.5) labels are independent.
    """
    rng = np.random.default_rng(seed)
    scores = rng.uniform(.05, .95, 64)
    labels = rng.binomial(1, .5, 64)
    permutation = rng.permutation(24)
    folds = np.empty(24, dtype=int)
    folds[permutation] = np.arange(24) % N_FOLDS
    return [
        {"id": f"synthetic-row-{g:03d}-{member}",
         "group_id": f"synthetic-group-{g:03d}",
         "split": "calibration" if g < 24 else "confirmation",
         "fold": int(folds[g]) if g < 24 else None,
         "score": float(scores[g]), "label": int(labels[g]),
         "review_status": "not_reviewed"}
        for g in range(64) for member in range(3)
    ]


def validate_fixture(rows):
    """Fail closed on ambiguous identities, group leakage or fold membership."""
    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate row ID")
    memberships = {}
    for r in rows:
        membership = (r["split"], r["fold"])
        if r["split"] not in ("calibration", "confirmation"):
            raise ValueError("unknown split")
        if r["split"] == "calibration":
            if type(r["fold"]) is not int or r["fold"] not in range(N_FOLDS):
                raise ValueError("invalid calibration fold")
        elif r["fold"] is not None:
            raise ValueError("confirmation must not belong to a fold")
        if r["group_id"] in memberships and memberships[r["group_id"]] != membership:
            raise ValueError("group crosses fold or split")
        memberships[r["group_id"]] = membership
        if r["label"] not in (0, 1) or not np.isfinite(r["score"]) or not 0 <= r["score"] <= 1:
            raise ValueError("invalid score or label")
    if {r["fold"] for r in rows if r["split"] == "calibration"} != set(range(N_FOLDS)):
        raise ValueError("all calibration folds required")
    if not any(r["split"] == "confirmation" for r in rows):
        raise ValueError("confirmation required")


def learned_state(calibrator):
    """Persist actual learned parameters, not merely fit counts."""
    model = calibrator._model
    attributes = ("X_thresholds_", "y_thresholds_", "X_min_", "X_max_")
    return {"metadata": calibrator.metadata,
            "parameters": {} if model is None else {
                name: np.asarray(getattr(model, name)).tolist() for name in attributes}}


def membership(rows):
    return {"ids": [r["id"] for r in rows],
            "groups": sorted({r["group_id"] for r in rows})}


def run_control(rows=None, seed=SEED):
    rows = deepcopy(make_fixture(seed) if rows is None else rows)
    validate_fixture(rows)
    calibration = [r for r in rows if r["split"] == "calibration"]
    confirmation = [r for r in rows if r["split"] == "confirmation"]

    def fit(part):
        # Only calibration rows may cross this fit boundary.
        assert all(r["split"] == "calibration" for r in part)
        return fit_tier_calibrator([r["score"] for r in part],
                                   [r["label"] for r in part], method=METHOD)

    manifests, oof, seen = [], {}, Counter()
    for fold in range(N_FOLDS):
        train = [r for r in calibration if r["fold"] != fold]
        evaluation = [r for r in calibration if r["fold"] == fold]
        fit_members, eval_members = membership(train), membership(evaluation)
        assert not set(fit_members["groups"]) & set(eval_members["groups"])
        assert not set(fit_members["ids"]) & set(eval_members["ids"])
        model = fit(train)
        predictions = model.predict([r["score"] for r in evaluation])
        for row, prediction in zip(evaluation, predictions):
            oof[row["id"]] = float(prediction)
            seen[row["id"]] += 1
        manifests.append({"fold": fold, "fit": fit_members, "evaluation": eval_members,
                          "fit_sha256": digest(train), "state": learned_state(model)})
    assert seen == Counter({r["id"]: 1 for r in calibration})
    final = fit(calibration)
    predictions = {
        "in_sample": final.predict([r["score"] for r in calibration]).tolist(),
        "oof": [oof[r["id"]] for r in calibration],
        "confirmation": final.predict([r["score"] for r in confirmation]).tolist(),
    }
    table, bins, records = [], [], []
    for name, part in (("in_sample", calibration), ("oof", calibration),
                       ("confirmation", confirmation)):
        metrics = compute_reliability_bins([r["label"] for r in part],
                                           predictions[name], n_bins=N_BINS)
        table.append({"evaluation": name, "n_rows": len(part),
                      "n_groups": len({r["group_id"] for r in part}),
                      "brier": metrics["brier"], "ece": metrics["ece"],
                      "n_bins": N_BINS})
        bins.extend({"evaluation": name, **b} for b in metrics["bins"])
        records.extend({**r, "evaluation": name, "prediction": p}
                       for r, p in zip(part, predictions[name]))
    return {"manifest": {
                "task_id": "AP348", "synthetic_only": True, "seed": seed,
                "method_fixed_a_priori": METHOD, "n_folds": N_FOLDS,
                "bin_edges": np.linspace(0, 1, N_BINS + 1).tolist(),
                "fixture_sha256": digest(rows), "fixture": rows,
                "confirmation_locked": membership(confirmation),
                "calibration": membership(calibration), "folds": manifests,
                "oof_counts": dict(sorted(seen.items())),
                "final_fit_sha256": digest(calibration), "final_state": learned_state(final),
                "selection": "none; fixed synthetic diagnostic; no threshold selection"},
            "summary": table, "bins": bins, "predictions": records}


def export_control(output_dir, result=None):
    result = run_control() if result is None else result
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, value in (("manifest", result["manifest"]), ("results", result)):
        (output_dir / f"{name}.json").write_text(
            json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    for name in ("summary", "bins", "predictions"):
        pd.DataFrame(result[name]).to_csv(output_dir / f"{name}.csv", index=False, na_rep="null")
    return pd.DataFrame(result["summary"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    print(export_control(args.output_dir).to_string(index=False))


if __name__ == "__main__":
    main()
