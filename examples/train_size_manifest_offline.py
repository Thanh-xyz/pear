"""Synthetic-only fit-membership evidence; no learned model or external data."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from eval.ablation import run_train_size_ablation

SEED = 42
FRACTIONS = (0.1, 0.25, 0.5, 1.0)


def canonical_json(value):
    """Hash contract: UTF-8, sorted object keys, compact JSON, ordered rows."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def content_hash(value):
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def build_fixture():
    """Twenty unequal train groups and four disjoint synthetic evaluation rows."""
    train = pd.DataFrame([
        {"id": f"synthetic-train-{group:02d}-{row}",
         "group_id": f"train-{group:02d}", "question": f"train-q-{group}-{row}",
         "source": "synthetic", "split": "synthetic_train"}
        for group in range(20) for row in range(1 + group % 3)
    ])
    evaluation = pd.DataFrame({
        "id": [f"synthetic-eval-{i:03d}" for i in range(4)],
        "group_id": [f"eval-{i:02d}" for i in range(4)],
        "question": [f"synthetic-q-{i}" for i in range(4)],
        "source": ["synthetic"] * 4, "split": ["synthetic_eval"] * 4,
        "correct_local": [True, False, False, True],
        "correct_flash": [False, True, False, False],
        "correct_pro": [True] * 4,
        "cost_local": [0.0] * 4, "cost_flash": [3.0] * 4,
        "cost_pro": [4.0] * 4,
    })
    return train, evaluation


class RecordingRouter:
    """Record actual fit input; fixed scores do NOT learn from that input."""

    def __init__(self, captures):
        self.captures = captures

    def fit(self, train_df):
        records = train_df.to_dict("records")
        self.captures.append({
            "ids": train_df["id"].tolist(),
            "group_ids": train_df["group_id"].drop_duplicates().tolist(),
            "members": train_df[["id", "group_id"]].to_dict("records"),
            "fit_input_sha256": content_hash(records),
        })
        return self

    def predict_proba(self, questions):
        scores = np.array([[0.5, 0.9, 0.9], [0.2, 0.5, 0.9],
                           [0.1, 0.2, 0.3], [0.8, 0.1, 0.9]])
        return np.array([scores[int(question.rsplit("-", 1)[1])] for question in questions])


def run_example(output_path=None, *, seed=SEED):
    """Run the real helper/default metrics; optionally write one strict JSON file."""
    train, evaluation = build_fixture()
    fixture = {"train": train.to_dict("records"),
               "evaluation": evaluation.to_dict("records")}
    captures = []
    results = run_train_size_ablation(
        train, evaluation, lambda: RecordingRouter(captures),
        fractions=FRACTIONS, seed=seed,
    )
    # pandas normalizes undefined metrics to null; strict dump below forbids NaN/Inf.
    result_records = json.loads(results.to_json(orient="records", double_precision=15))
    manifests = [{"seed": seed, "fraction": result["fraction"],
                  "n_train_rows": result["n_train_rows"],
                  "n_train_groups": result["n_train_groups"], **capture}
                 for result, capture in zip(result_records, captures, strict=True)]
    report = {
        "schema_version": 1, "synthetic_only": True,
        "label": "offline_method_check_not_real_val_test_or_learning_curve",
        "training": "fit_records_only_no_learning; predictions_fixed_independent_of_train_size",
        "metric_evaluator": "eval.ablation default evaluator (unchanged)",
        "hash_contract": "sha256 of UTF-8 sorted-key compact JSON records; row order preserved",
        "seed": seed, "fractions": list(FRACTIONS), "fixture": fixture,
        "fixture_sha256": content_hash(fixture),
        "train_input_sha256": content_hash(fixture["train"]),
        "evaluation_input_sha256": content_hash(fixture["evaluation"]),
        "manifests": manifests, "results": result_records,
    }
    payload = canonical_json(report) + "\n"
    if output_path is not None:
        Path(output_path).write_text(payload, encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    report = run_example(args.output, seed=args.seed)
    if args.output is None:
        print(canonical_json(report))


if __name__ == "__main__":
    main()
