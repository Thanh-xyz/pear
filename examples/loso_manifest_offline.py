"""Synthetic LOSO membership evidence, not a real generalization benchmark."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from eval.ablation import run_loso_ablation

MEMBER_COLUMNS = ["id", "group_id", "source"]


def canonical_json(value):
    """Stable UTF-8 JSON: sorted keys, compact separators, ordered rows, no NaN."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def content_hash(value):
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def build_fixture():
    """Four invented sources with both pairwise and four-source shared groups."""
    records = []
    for source, pair in [("synthetic-A", "AB"), ("synthetic-B", "AB"),
                         ("synthetic-C", "CD"), ("synthetic-D", "CD")]:
        for row, group in enumerate([f"unique-{source}", f"pair-{pair}", "all-sources"]):
            records.append({"id": f"{source}-{row:03d}", "group_id": group,
                            "source": source, "question": f"Invented item {source}/{row}"})
    return pd.DataFrame(records)


def members(frame):
    return frame[MEMBER_COLUMNS].to_dict("records")


class RecordingRouter:
    """Fake fit only records membership; no learning, predictions or model load."""

    def fit(self, train_df):
        self.train_members = members(train_df)
        return self


def run_example(output_path=None, *, frame=None):
    """Call the unchanged LOSO helper and capture actual fit/evaluator inputs.

    `frame` is only for caller-supplied synthetic fixtures, never held-out data.
    Purged membership is the input-ID complement of the two observed inputs;
    no separate implementation of the helper's splitting algorithm is used.
    """
    frame = build_fixture() if frame is None else frame.copy(deep=True)
    for column in MEMBER_COLUMNS:
        if column not in frame or not frame[column].map(
                lambda value: isinstance(value, str) and bool(value.strip())).all():
            raise ValueError(f"Expected nonempty string {column}")
    if frame["id"].duplicated().any():
        raise ValueError("Expected unique id values")
    if frame["source"].nunique() != 4:
        raise ValueError("Expected exactly four synthetic sources")
    fixture = frame.to_dict("records")
    captures = []

    def evaluate(router, evaluation):
        train_members, eval_members = router.train_members, members(evaluation)
        observed_ids = {row["id"] for row in train_members + eval_members}
        purged = members(frame.loc[~frame["id"].isin(observed_ids)])
        capture = {"held_out_source": evaluation["source"].iloc[0],
                   "train": train_members, "eval": eval_members, "purged": purged}
        captures.append(capture)
        # Deliberately no fake accuracy/AUC: this evaluator audits membership only.
        return {"membership_only": True}

    results = run_loso_ablation(frame, RecordingRouter, evaluator=evaluate)
    result_records = json.loads(results.to_json(orient="records"))
    manifests = []
    for capture, result in zip(captures, result_records, strict=True):
        manifest = {**capture, "n_train": result["n_train"],
                    "n_eval": result["n_eval"],
                    "n_overlap_dropped": result["n_overlap_dropped"]}
        manifests.append({**manifest, "manifest_sha256": content_hash(manifest)})
    report = {
        "schema_version": 1, "synthetic_only": True,
        "label": "offline_membership_check_not_real_loso_or_generalization_result",
        "evaluator": "injected membership recorder; no predictive metrics",
        "hash_contract": "SHA-256 UTF-8 sorted-key compact JSON; row order preserved; digest excludes itself",
        "fixture": fixture, "fixture_sha256": content_hash(fixture),
        "manifests": manifests, "results": result_records,
    }
    report["report_sha256"] = content_hash(report)
    if output_path is not None:
        Path(output_path).write_text(canonical_json(report) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = run_example(args.output)
    if args.output is None:
        print(canonical_json(report))


if __name__ == "__main__":
    main()
