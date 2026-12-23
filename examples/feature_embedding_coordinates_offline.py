"""AP324: synthetic classifier coordinate-contract controls; no encoder or API."""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.feature_ablation import run_embedding_feature_ablation
from src.features import FEATURE_COLUMNS, extract_question_features

SEED = 324
PERMUTATION = (1, 0, 2)
ATOL = 1e-7


class RecordingHead(LogisticRegression):
    """Actual sklearn fit, retaining the exact fit matrix and labels."""

    def fit(self, X, y, sample_weight=None):
        self.fit_X_ = X.copy()
        self.fit_y_ = y.copy()
        self.fit_calls_ = getattr(self, "fit_calls_", 0) + 1
        return super().fit(X, y, sample_weight=sample_weight)


def make_fixture():
    frames, embeddings = [], {}
    for split, count in (("train", 24), ("eval", 12)):
        rows = []
        for i in range(count):
            identity = f"{split}-{i:02}"
            # Paired classes share manual features/source. The first two axes
            # encode opposite class signals; axis 2 is a small identity marker.
            sign = 1.0 if i % 2 else -1.0
            embeddings[identity] = [6 * sign, -6 * sign, (i // 2 + 1) / 100]
            rows.append({"id": identity, "group_id": f"group-{identity}",
                         "question": f"Synthetic {split} item {chr(65 + i)}: x + 2?",
                         "source": f"source-{(i // 2) % 2}",
                         "target": "toy-positive" if sign > 0 else "toy-negative"})
        frames.append(pd.DataFrame(rows, index=np.arange(count)[::-1] + 100))
    return *frames, embeddings


def _digest(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False,
                                    allow_nan=False).encode()).hexdigest()


def run_example():
    train, evaluation, embeddings = make_fixture()
    original = (train.copy(deep=True), evaluation.copy(deep=True), deepcopy(embeddings))
    for column in ("id", "group_id", "question"):
        assert set(train[column]).isdisjoint(evaluation[column])
    fixture = {"train": train.to_dict("records"), "eval": evaluation.to_dict("records"),
               "embeddings": embeddings}
    results, matrices, paired, summaries = {}, {}, [], []
    for shuffled in (False, True):
        for mode in ("original", "synchronized", "eval_only"):
            condition = mode + ("_reordered" if shuffled else "")
            tr = train.sample(frac=1, random_state=11) if shuffled else train.copy()
            ev = evaluation.sample(frac=1, random_state=12) if shuffled else evaluation.copy()
            mapping = {key: np.asarray(value)[list(PERMUTATION)].tolist()
                       if mode == "synchronized" or (mode == "eval_only" and key.startswith("eval-"))
                       else list(value) for key, value in embeddings.items()}
            if shuffled:
                mapping = dict(reversed(list(mapping.items())))
            before = deepcopy(mapping)

            def evaluate(head, X, supplied):
                pd.testing.assert_frame_equal(supplied, ev)
                assert head.fit_calls_ == 1
                np.testing.assert_array_equal(head.fit_y_, tr.target.to_numpy())
                np.testing.assert_array_equal(head.fit_X_[:, :3], [mapping[k] for k in tr.id])
                np.testing.assert_array_equal(X[:, :3], [mapping[k] for k in supplied.id])
                return {"synthetic_accuracy": float(np.mean(head.predict(X) == supplied.target))}

            result = run_embedding_feature_ablation(
                tr, ev, mapping, target_col="target", evaluator=evaluate,
                head=RecordingHead(solver="lbfgs", tol=1e-12, max_iter=2000), seed=SEED)
            assert mapping == before
            results[condition] = result
            matrices[condition] = {}
            scaler = StandardScaler().fit(extract_question_features(tr.question))
            vocabulary = tuple(sorted(set(tr.source)))
            assert result.source_vocabulary == vocabulary
            np.testing.assert_array_equal(result.manual_scaler.mean_, scaler.mean_)
            for name, variant in result.variants.items():
                assert variant.head.random_state == SEED
                assert variant.head.n_iter_.max() < variant.head.max_iter
                np.testing.assert_array_equal(variant.head.fit_X_, variant.train_features)
                expected_names = tuple(f"embedding_{i}" for i in range(3))
                if name != "embedding_only":
                    expected_names += tuple(f"manual:{x}" for x in FEATURE_COLUMNS)
                if name == "embedding_manual_source":
                    expected_names += tuple(f"source:{x}" for x in vocabulary)
                assert variant.feature_names == expected_names
                for frame, actual in ((tr, variant.train_features), (ev, variant.eval_features)):
                    blocks = [np.asarray([mapping[k] for k in frame.id])]
                    if name != "embedding_only":
                        blocks.append(scaler.transform(extract_question_features(frame.question)))
                    if name == "embedding_manual_source":
                        blocks.append(np.asarray([[float(s == v) for v in vocabulary] for s in frame.source]))
                    np.testing.assert_array_equal(actual, np.concatenate(blocks, axis=1))
                reference = results["original"].variants[name]
                # Align by ID, never by incoming row position or pandas index.
                order = ev.id.tolist()
                baseline_order = [evaluation.id.tolist().index(k) for k in order]
                prediction = variant.head.predict(variant.eval_features)
                probability = variant.head.predict_proba(variant.eval_features)
                reference_pred = reference.head.predict(reference.eval_features)[baseline_order]
                reference_prob = reference.head.predict_proba(reference.eval_features)[baseline_order]
                np.testing.assert_array_equal(variant.head.classes_, reference.head.classes_)
                # All nonembedding columns must remain identical by ID.
                for frame, actual, base_frame, base_matrix in (
                    (tr, variant.train_features, train, reference.train_features),
                    (ev, variant.eval_features, evaluation, reference.eval_features)):
                    indices = [base_frame.id.tolist().index(k) for k in frame.id]
                    np.testing.assert_allclose(actual[:, 3:], base_matrix[indices, 3:], atol=ATOL, rtol=0)
                changed = int(np.sum(prediction != reference_pred))
                delta = float(np.max(np.abs(probability - reference_prob)))
                accuracy = float(np.mean(prediction == ev.target))
                if mode != "eval_only":
                    np.testing.assert_array_equal(prediction, reference_pred)
                    np.testing.assert_allclose(probability, reference_prob, atol=ATOL, rtol=0)
                else:
                    assert changed == len(ev) and accuracy == 0.0
                    # Only eval coordinates changed: fitted state stays fixed
                    # relative to the original run with the same row order.
                    same_order = results["original_reordered" if shuffled else "original"].variants[name]
                    np.testing.assert_array_equal(variant.head.coef_, same_order.head.coef_)
                    np.testing.assert_array_equal(variant.head.intercept_, same_order.head.intercept_)
                summaries.append({"condition": condition, "variant": name,
                                  "synthetic_accuracy": accuracy, "changed_predictions": changed,
                                  "max_probability_delta": delta,
                                  "diagnostic_only": variant.diagnostic_only})
                matrices[condition][name] = {
                    "train_ids": tr.id.tolist(), "eval_ids": order,
                    "mapping_insertion_ids": list(mapping),
                    "feature_names": list(variant.feature_names),
                    "train": variant.train_features.tolist(), "eval": variant.eval_features.tolist()}
                for i, identity in enumerate(order):
                    paired.append({"condition": condition, "variant": name, "id": identity,
                                   "target": ev.target.iloc[i], "prediction": prediction[i],
                                   "baseline_prediction": reference_pred[i],
                                   "class_order": variant.head.classes_.tolist(),
                                   "probability": probability[i].tolist(),
                                   "baseline_probability": reference_prob[i].tolist()})
    pd.testing.assert_frame_equal(train, original[0])
    pd.testing.assert_frame_equal(evaluation, original[1])
    assert embeddings == original[2]
    report = {"task_id": "AP324", "seed": SEED, "permutation": list(PERMUTATION),
              "coordinate_rule": "new[j] = old[permutation[j]]; manual/source unchanged",
              "probability_atol": ATOL, "probability_rtol": 0,
              "n_train": len(train), "n_eval": len(evaluation), "n_fits": len(summaries),
              "fixture_sha256": _digest(fixture), "metrics": summaries,
              "inputs_unchanged": True, "usage": None, "cost_usd": None,
              "limitation": "Synthetic classifier input contract only; not real embedding quality or completed held-out ablation."}
    return {"fixture": fixture, "report": report, "matrices": matrices, "paired": paired,
            "results": results}


def write_artifacts(output_dir, run):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for name in ("fixture", "report", "matrices", "paired"):
        path = output_dir / f"{name}.json"
        path.write_text(json.dumps(run[name], ensure_ascii=False, indent=2, sort_keys=True,
                                   allow_nan=False) + "\n", encoding="utf-8")
        manifest[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    run = run_example()
    write_artifacts(args.output_dir, run)
    print(json.dumps(run["report"], ensure_ascii=False))
