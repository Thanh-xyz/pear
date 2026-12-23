"""Real fitting on invented four-source data; not a generalization benchmark."""
from __future__ import annotations

import argparse
import itertools
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, roc_auc_score

from eval.ablation import run_loso_ablation
from examples.loso_manifest_offline import canonical_json, content_hash, members
from examples.train_size_learned_offline import LearnedRouter, SEED, TIERS


def build_fixture(seed=SEED):
    rng = np.random.default_rng(seed)
    rows = []
    for source, pair in (("synthetic-A", "AB"), ("synthetic-B", "AB"),
                         ("synthetic-C", "CD"), ("synthetic-D", "CD")):
        for group in (f"unique-{source}", f"pair-{pair}", "all-sources"):
            for index, signs in enumerate(itertools.product((-1, 1), repeat=3)):
                x, y, z = np.round(np.asarray(signs) + rng.uniform(-0.08, 0.08, 3), 6)
                rows.append({
                    "id": f"{source}-{group}-{index}", "source": source, "group_id": group,
                    "question": (f"Invented {source}/{group}/{index}: "
                                 f"x={x:.6f} y={y:.6f} z={z:.6f}"),
                    "correct_local": bool(x > 0), "correct_flash": bool(x + y > -1),
                    "correct_pro": bool(x + y + z > -2),
                })
    return pd.DataFrame(rows)


class LOSOLearnedRouter(LearnedRouter):
    """Reuse the toy three-head classifier, capturing actual fit inputs/state."""

    def fit(self, train_df):
        super().fit(train_df)
        self.capture["train"] = members(train_df)
        self.capture["fit_rows"] = train_df.to_dict("records")
        state = [{"mean": head[0].mean_.tolist(), "scale": head[0].scale_.tolist(),
                  "classes": head[-1].classes_.tolist(),
                  "coef": head[-1].coef_.tolist(), "intercept": head[-1].intercept_.tolist()}
                 for head in self.heads]
        self.capture["model_state"] = state
        self.capture["model_sha256"] = content_hash(state)
        return self


def run_example(output_dir=None, *, frame=None, seed=SEED):
    """Record helper-observed fit/eval; purge is their input-ID complement."""
    frame = build_fixture(seed) if frame is None else frame.copy(deep=True)
    for column in ("id", "source", "group_id", "question"):
        if column not in frame or not frame[column].map(
                lambda value: isinstance(value, str) and bool(value.strip())).all():
            raise ValueError(f"Expected nonempty string {column}")
    if frame.id.duplicated().any() or frame.source.nunique() != 4:
        raise ValueError("Expected unique IDs and exactly four synthetic sources")
    for tier in TIERS:
        if not frame[f"correct_{tier}"].map(lambda value: isinstance(value, (bool, np.bool_))).all():
            raise ValueError("Expected synthetic boolean targets")
    captures, routers = [], []

    def factory():
        router = LOSOLearnedRouter(seed=seed)
        routers.append(router)  # keep instances alive, each fold must be fresh
        return router

    def evaluate(router, evaluation):
        scores = router.predict_proba(evaluation.question.tolist())
        capture = router.capture
        capture["held_out_source"] = evaluation.source.iloc[0]
        capture["eval"] = members(evaluation)
        capture["eval_rows"] = evaluation.to_dict("records")
        capture["evaluation_input_sha256"] = content_hash(capture["eval_rows"])
        observed = {row["id"] for row in capture["train"] + capture["eval"]}
        capture["purged"] = members(frame.loc[~frame.id.isin(observed)])
        capture["purged_ids"] = [row["id"] for row in capture["purged"]]
        if set(row["source"] for row in capture["train"]) & set(evaluation.source):
            raise AssertionError("Held-out source leaked into fit")
        if set(row["group_id"] for row in capture["train"]) & set(evaluation.group_id):
            raise AssertionError("Group leakage")
        metrics = {}
        for index, tier in enumerate(TIERS):
            target = evaluation[f"correct_{tier}"].to_numpy(dtype=int)
            metrics[f"{tier}_accuracy"] = float(accuracy_score(target, scores[:, index] >= 0.5))
            defined = len(set(target)) == 2
            metrics[f"{tier}_auc"] = float(roc_auc_score(target, scores[:, index])) if defined else None
            metrics[f"{tier}_auc_reason"] = None if defined else "single_class_evaluation"
        captures.append(capture)
        return metrics

    results = run_loso_ablation(frame, factory, evaluator=evaluate).to_dict("records")
    manifests = []
    for capture, result in zip(captures, results, strict=True):
        counts = {key: result[key] for key in ("n_train", "n_eval", "n_overlap_dropped")}
        if list(counts.values()) != [len(capture[key]) for key in ("train", "eval", "purged")]:
            raise AssertionError("Observed membership differs from helper counts")
        manifest = {**capture, **counts}
        manifests.append({**manifest, "manifest_sha256": content_hash(manifest)})
    report = {
        "schema_version": 1, "synthetic_only": True, "seed": seed,
        "label": "synthetic_fitted_loso_demo_not_real_generalization_evidence",
        "training": "fresh StandardScaler + LogisticRegression per tier per fold",
        "metric_evaluator": "per-tier accuracy at 0.5 and ROC AUC from actual predictions",
        "apgr": None, "apgr_reason": "no cost fixture; not a cost-quality experiment",
        "api_usage_tokens": None, "billed_cost_usd": None,
        "hash_contract": "SHA256 UTF-8 sorted-key compact JSON, ordered rows; digest excludes itself",
        "fixture": frame.to_dict("records"),
        "fixture_sha256": content_hash(frame.to_dict("records")),
        "manifests": manifests, "results": results,
    }
    report["report_sha256"] = content_hash(report)
    if output_dir is not None:
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)
        for name, value in (("report", report), ("manifest", manifests), ("result", results)):
            (directory / f"{name}.json").write_text(canonical_json(value) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    print(canonical_json(run_example(args.output_dir, seed=args.seed)))


if __name__ == "__main__":
    main()
