"""AP238: train-only source vocabulary metamorphic control, synthetic/offline."""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import pickle
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.feature_ablation import run_embedding_feature_ablation

SEED = 238


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    allow_nan=False).encode()).hexdigest()


class RecordingHead(LogisticRegression):
    """Real fitted head retaining fit scope for the evaluator audit."""

    def fit(self, X, y, sample_weight=None):
        self.fit_X_ = X.copy()
        self.fit_y_ = y.copy()
        self.fit_calls_ = getattr(self, "fit_calls_", 0) + 1
        return super().fit(X, y, sample_weight=sample_weight)


def make_fixture():
    frames = []
    for split, count in (("train", 12), ("eval", 6)):
        frames.append(pd.DataFrame([{
            "id": f"{split}-{i}", "group_id": f"{split}-group-{i}",
            "question": f"Synthetic {split} item {chr(97 + i)}: x + 2?",
            "source": (f"known-{i % 2}" if split == "train"
                       else f"unseen-{i % 2}"),
            "target": f"toy-class-{i % 2}",
        } for i in range(count)], index=list(range(count))[::-1]))
    # Identity marker makes train/eval row order observable; not encoder output.
    embeddings = {identity: [float(i + 1), float((i % 3) - 1)]
                  for i, identity in enumerate([key for f in frames for key in f.id])}
    return *frames, embeddings


def run_example(*, seed=SEED):
    train, evaluation, embeddings = make_fixture()
    originals = (train.copy(deep=True), evaluation.copy(deep=True), deepcopy(embeddings))
    fixture = {"train": train.to_dict("records"), "eval": evaluation.to_dict("records"),
               "embeddings": embeddings}
    conditions = {"unseen_baseline": evaluation.copy(deep=True),
                  "unseen_renamed": evaluation.assign(source=[f"renamed-{i % 2}" for i in range(6)]),
                  "unseen_permuted": evaluation.assign(source=evaluation.source.to_numpy()[::-1]),
                  "known_control": evaluation.copy(deep=True)}
    conditions["known_control"].iloc[0, evaluation.columns.get_loc("source")] = "known-1"
    results, records, paired, audits = {}, [], [], []
    for condition, frame in conditions.items():
        def evaluate(head, X, supplied):
            # Audit fitted scope BEFORE reading any eval target for scoring.
            assert head.fit_calls_ == 1
            np.testing.assert_array_equal(head.fit_y_, train.target.to_numpy())
            np.testing.assert_array_equal(head.fit_X_[:, :2],
                                          [embeddings[key] for key in train.id])
            assert supplied.id.tolist() == evaluation.id.tolist()
            np.testing.assert_array_equal(X[:, :2], [embeddings[key] for key in supplied.id])
            audits.append({"condition": condition, "fit_ids": train.id.tolist(),
                           "eval_ids": supplied.id.tolist(), "fit_calls": head.fit_calls_})
            return {"synthetic_target_accuracy": float(np.mean(
                head.predict(X) == supplied.target.to_numpy()))}

        result = run_embedding_feature_ablation(
            train, frame, embeddings, target_col="target", evaluator=evaluate,
            head=RecordingHead(max_iter=2000), seed=seed)
        results[condition] = result
        known = int(frame.source.isin(result.source_vocabulary).sum())
        for name, variant in result.variants.items():
            metric = result.metrics.set_index("variant").loc[name]
            baseline = results["unseen_baseline"].variants[name]
            prediction = variant.head.predict(variant.eval_features)
            reference = baseline.head.predict(baseline.eval_features)
            fit_hash = hashlib.sha256(pickle.dumps(variant.head)).hexdigest()
            records.append({"condition": condition, "variant": name,
                "n_known": known, "n_unseen": len(frame) - known,
                "n_eval": len(frame), "diagnostic_only": variant.diagnostic_only,
                "synthetic_target_accuracy": float(metric.synthetic_target_accuracy),
                "fitted_head_sha256": fit_hash,
                "same_fitted_head": pickle.dumps(variant.head) == pickle.dumps(baseline.head),
                "same_train_features": bool(np.array_equal(variant.train_features, baseline.train_features)),
                "same_eval_features": bool(np.array_equal(variant.eval_features, baseline.eval_features)),
                "changed_predictions": int(np.sum(prediction != reference))})
            for i, identity in enumerate(frame.id):
                paired.append({"condition": condition, "variant": name, "id": identity,
                               "source": frame.source.iloc[i], "prediction": str(prediction[i])})
    pd.testing.assert_frame_equal(train, originals[0])
    pd.testing.assert_frame_equal(evaluation, originals[1])
    assert embeddings == originals[2]
    report = {"task_id": "AP238", "seed": seed, "n_train": len(train),
              "n_eval_per_condition": len(evaluation), "fixture_sha256": digest(fixture),
              "source_vocabulary": list(results["unseen_baseline"].source_vocabulary),
              "metrics": records, "evaluator_audits": audits, "usage": None,
              "cost_usd": None, "inputs_unchanged": True,
              "warning": "Synthetic encoding regression only, not APGR, LOSO or real-data generalization. Unknown sources share an all-zero block; invariance does not establish absence of source shortcuts."}
    return {"fixture": fixture, "conditions": conditions, "results": results,
            "report": report, "paired": paired}


def write_artifacts(output_dir, run):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    payloads = {"fixture.json": run["fixture"], "report.json": run["report"],
                "paired.json": run["paired"],
                "conditions.json": {key: frame.to_dict("records")
                                    for key, frame in run["conditions"].items()}}
    for name, payload in payloads.items():
        (output_dir / name).write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                                indent=2, allow_nan=False) + "\n", encoding="utf-8")
    manifest = {name: hashlib.sha256((output_dir / name).read_bytes()).hexdigest()
                for name in payloads}
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    run = run_example()
    write_artifacts(args.output_dir, run)
    print(json.dumps(run["report"], ensure_ascii=False, sort_keys=True))
