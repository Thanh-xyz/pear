"""Offline rounding/membership audit using the real ablation helper, not a model."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd

from eval.ablation import run_train_size_ablation
from examples.train_size_manifest_offline import canonical_json, content_hash

SEED = 42
FRACTIONS = (0.1, 0.2, 0.25, 0.5, 1.0)
CASES = {"small_equal": (2, 2, 2), "large_equal": (2,) * 20,
         "small_unequal": (1, 4, 9)}


def build_fixture(sizes):
    train = pd.DataFrame([
        {"id": f"train-{g:02d}-{r}", "group_id": f"train-{g:02d}",
         "question": f"training question {g} row {r}"}
        for g, size in enumerate(sizes) for r in range(size)
    ])
    evaluation = pd.DataFrame([
        {"id": f"eval-{i}", "group_id": f"eval-{i}",
         "question": f"evaluation question {i}", "target": i % 2}
        for i in range(4)
    ])
    return train, evaluation


def membership(frame):
    """Set hashes ignore input ordering; row hash also binds each ID to its group."""
    groups = sorted(frame.group_id.unique().tolist())
    rows = sorted(frame[["id", "group_id"]].to_dict("records"), key=lambda r: r["id"])
    return {"group_ids": groups, "row_members": rows,
            "group_members_sha256": content_hash(groups),
            "row_members_sha256": content_hash(rows)}


class SpyRouter:
    def __init__(self, captures):
        self.captures = captures

    def fit(self, frame):
        self.capture = {**membership(frame), "n_train_groups": frame.group_id.nunique(),
                        "n_train_rows": len(frame)}
        self.captures.append(self.capture)
        return self


def audit_fit(manifest, capture):
    """Fail on count, identity or digest drift, including equal-count substitutions."""
    for key in ("n_train_groups", "n_train_rows", "group_ids", "row_members",
                "group_members_sha256", "row_members_sha256"):
        if manifest[key] != capture[key]:
            raise ValueError(f"manifest/actual fit mismatch: {key}")


def run_case(sizes, *, fractions=FRACTIONS, seed=SEED):
    train, evaluation = build_fixture(sizes)
    captures, eval_hashes = [], []

    def evaluate(router, frame):
        # Fixed perfect synthetic predictions: no learning, AUC or APGR claim.
        eval_hashes.append(content_hash(frame.to_dict("records")))
        predictions = np.arange(len(frame)) % 2
        return {"synthetic_accuracy": float(np.mean(predictions == frame.target.to_numpy()))}

    results = run_train_size_ablation(
        train, evaluation, lambda: SpyRouter(captures),
        fractions=fractions, seed=seed, evaluator=evaluate,
    )
    # Independent reconstruction, never derived from the spy's observed input.
    groups = sorted(train.group_id.unique().tolist())
    order = np.random.default_rng(seed).permutation(len(groups))
    manifests, seen = [], {}
    for index, (result, capture) in enumerate(zip(results.to_dict("records"), captures, strict=True)):
        count = math.ceil(result["fraction"] * len(groups))
        selected = {groups[i] for i in order[:count]}
        expected = train.loc[train.group_id.isin(selected)]
        manifest = {**membership(expected), "n_train_groups": count,
                    "n_train_rows": len(expected)}
        audit_fit(manifest, capture)
        if (result["n_train_rows"], result["n_train_groups"]) != (len(expected), count):
            raise ValueError("ablation result/manifest count mismatch")
        digest = capture["group_members_sha256"]
        first = seen.setdefault(digest, index)
        manifests.append({**result, **manifest, "requested_fraction": result["fraction"],
                          "realized_group_fraction": count / len(groups),
                          "realized_row_fraction": len(expected) / len(train),
                          "same_members_as_index": first if first != index else None,
                          "repeated_membership": first != index,
                          "evaluation_sha256": eval_hashes[index]})
    assert len(set(eval_hashes)) == 1
    return {"sizes": list(sizes), "n_total_groups": len(groups), "n_total_rows": len(train),
            "fixture_sha256": content_hash({"train": train.to_dict("records"),
                                            "evaluation": evaluation.to_dict("records")}),
            "captures": captures, "manifests": manifests,
            "n_fit_calls": len(captures), "n_distinct_memberships": len(seen)}


def run_example(output_path=None):
    report = {"synthetic_only": True, "seed": SEED, "fractions": list(FRACTIONS),
              "training": "spy only; deterministic evaluator; no learned model",
              "hash_contract": "SHA256 UTF8 sorted-key compact JSON; sorted group IDs and row IDs",
              "cases": {name: run_case(sizes) for name, sizes in CASES.items()}}
    if output_path is not None:
        Path(output_path).write_text(canonical_json(report) + "\n", encoding="utf-8")
    return report


def summary_table(report):
    columns = ["case", "requested_fraction", "n_train_groups", "n_train_rows",
               "group_members_sha256", "same_members_as_index", "repeated_membership",
               "realized_group_fraction", "realized_row_fraction", "synthetic_accuracy"]
    return pd.DataFrame([{**row, "case": name} for name, case in report["cases"].items()
                         for row in case["manifests"]])[columns]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(summary_table(run_example(args.output)).to_string(index=False))
