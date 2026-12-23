"""Synthetic binary LOSO AUC domain/coverage demo; never a real benchmark."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from eval.ablation import run_loso_ablation
from examples.loso_manifest_offline import canonical_json, content_hash, members

SEED = 419


def build_fixture(seed=SEED):
    """Invented binary outcome, NOT the project's routing labels."""
    rng = np.random.default_rng(seed)
    rows = []
    for source, targets in (("synthetic-A", [0] * 4), ("synthetic-B", [1] * 6),
                            ("synthetic-C", [0, 1] * 4), ("synthetic-D", [0, 1] * 5)):
        for i, target in enumerate(targets):
            center = 0 if source in ("synthetic-A", "synthetic-B") else 2 * target - 1
            rows.append({"id": f"{source}-{i}", "group_id": f"group-{source}-{i}",
                         "source": source, "question": f"Invented {source} item {i}",
                         "x": float(center + rng.uniform(-0.05, 0.05)), "target": target})
    return pd.DataFrame(rows)


class FittedBinaryClassifier:
    """Fresh scaler and classifier; fitting has no access to evaluation rows."""

    def __init__(self, seed):
        self.model = make_pipeline(StandardScaler(), LogisticRegression(random_state=seed))

    def fit(self, train):
        if train.target.nunique() != 2:
            raise ValueError("This example requires two training classes per fold")
        self.model.fit(train[["x"]], train.target)
        self.train_rows = train.to_dict("records")
        return self


def run_example(output_dir=None, *, frame=None, seed=SEED):
    """Use the unchanged LOSO helper; aggregate observed predictions explicitly."""
    frame = build_fixture(seed) if frame is None else frame.copy(deep=True)
    for column in ("id", "group_id", "source", "question"):
        if column not in frame or not frame[column].map(
                lambda x: isinstance(x, str) and bool(x.strip())).all():
            raise ValueError(f"Expected nonempty string {column}")
    if frame.source.nunique() != 4 or not frame.id.is_unique or not frame.group_id.is_unique:
        raise ValueError("Expected four sources and disjoint unique IDs/groups")
    if not frame.target.isin([0, 1]).all() or not np.isfinite(frame.x.to_numpy(dtype=float)).all():
        raise ValueError("Expected binary synthetic targets and finite features")
    folds, oof = [], []

    def evaluate(router, evaluation):
        scores = router.model.predict_proba(evaluation[["x"]])[:, 1]
        target = evaluation.target.to_numpy(dtype=int)
        defined = len(set(target)) == 2
        train = pd.DataFrame(router.train_rows)
        fold = {"held_out_source": evaluation.source.iloc[0],
                "train": members(train), "eval": members(evaluation),
                "fit_rows": router.train_rows, "eval_rows": evaluation.to_dict("records"),
                "fit_input_sha256": content_hash(router.train_rows),
                "n_train": len(train), "n_eval": len(evaluation),
                "n_train_classes": int(train.target.nunique()),
                "n_eval_classes": len(set(target)),
                "eval_class_counts": {str(c): int((target == c).sum()) for c in (0, 1)},
                "scores": scores.tolist(),
                "auc": float(roc_auc_score(target, scores)) if defined else None,
                "auc_reason": None if defined else "single_class_evaluation"}
        folds.append(fold)
        oof.extend({"id": row_id, "source": fold["held_out_source"],
                    "target": int(y), "score": float(p)}
                   for row_id, y, p in zip(evaluation.id, target, scores, strict=True))
        # Keep nullable AUC in Python records, avoiding pandas NaN coercion.
        return {"n_eval_classes": fold["n_eval_classes"]}

    counts = run_loso_ablation(frame, lambda: FittedBinaryClassifier(seed), evaluator=evaluate)
    for fold, row in zip(folds, counts.to_dict("records"), strict=True):
        assert (fold["n_train"], fold["n_eval"]) == (row["n_train"], row["n_eval"])
        assert row["n_overlap_dropped"] == 0
    valid = [fold for fold in folds if fold["auc"] is not None]
    valid_rows = sum(fold["n_eval"] for fold in valid)
    summary = {"total_folds": len(folds), "valid_auc_folds": len(valid),
               "undefined_auc_folds": len(folds) - len(valid), "total_eval_rows": len(oof),
               "valid_auc_eval_rows": valid_rows, "undefined_auc_eval_rows": len(oof) - valid_rows,
               "fold_coverage": len(valid) / len(folds), "row_coverage": valid_rows / len(oof),
               "macro_valid_fold_auc": float(np.mean([f["auc"] for f in valid])) if valid else None,
               "macro_auc_reason": None if valid else "no_valid_auc_folds",
               "pooled_oof_auc": float(roc_auc_score([r["target"] for r in oof],
                                                    [r["score"] for r in oof]))}
    report = {"schema_version": 1, "synthetic_only": True, "seed": seed,
              "fixture": frame.to_dict("records"),
              "fixture_sha256": content_hash(frame.to_dict("records")),
              "folds": folds, "oof": oof, "summary": summary,
              "api_usage_tokens": None, "billed_cost_usd": None}
    report["report_sha256"] = content_hash(report)
    if output_dir is not None:
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "report.json").write_text(canonical_json(report) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    print(canonical_json(run_example(args.output_dir, seed=args.seed)))


if __name__ == "__main__":
    main()
