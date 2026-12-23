"""AP353: synthetic ID-alignment metamorphism; no encoder, files or live API."""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.feature_ablation import run_embedding_feature_ablation

SEED = 353
ATOL = 1e-12
VARIANTS = ("embedding_only", "embedding_manual", "embedding_manual_source")


class DeterministicHead(ClassifierMixin, BaseEstimator):
    """Nearest class centroid, sorted before reduction: no iterative solver noise.

    Every feature participates in distances. The unique first embedding coordinate
    supplies a stable summation order, not an ID lookup or prediction shortcut.
    """

    def __init__(self, random_state=None):
        self.random_state = random_state

    def fit(self, X, y):
        self.fit_X_ = X.copy()
        self.fit_y_ = y.copy()
        self.classes_ = np.unique(y)
        order = np.argsort(X[:, 0], kind="stable")
        X, y = X[order], y[order]
        self.centroids_ = np.stack([X[y == label].mean(axis=0) for label in self.classes_])
        return self

    def predict_proba(self, X):
        scores = -np.mean((X[:, None, :] - self.centroids_[None, :, :]) ** 2, axis=2)
        scores -= scores.max(axis=1, keepdims=True)
        weights = np.exp(scores)
        return weights / weights.sum(axis=1, keepdims=True)

    def predict(self, X):
        return self.classes_[self.predict_proba(X).argmax(axis=1)]


def make_fixture():
    train = pd.DataFrame({
        "id": [f"{i:04d}" for i in range(1, 7)],
        "group_id": [f"train-group-{i}" for i in range(6)],
        "question": ["x+1?", "Tính 12*3", "Chứng minh x>0", "x^2=16?",
                     r"Tính \sqrt{25}", "Có bao nhiêu số 123?"],
        "source": ["z", "a", "a", "z", "z", "a"],
        "target": ["toy-negative", "toy-positive"] * 3,
    }, index=[91, -5, 22, 7, 300, 14])
    # Intentionally no evaluation target; these rows are synthetic probes only.
    evaluation = pd.DataFrame({
        "id": [f"{i:04d}" for i in range(7, 11)],
        "group_id": [f"probe-group-{i}" for i in range(4)],
        "question": ["x+7?", "Tính 28*4", "Chứng minh y>3", "y^2=81?"],
        "source": ["unseen", "a", "z", "unseen"],
    }, index=[22, 808, -2, 91])
    ids = train.id.tolist() + evaluation.id.tolist()
    vectors = {key: [(-20.0 if i % 2 == 0 else 20.0) + i / 100, i / 10, 0.25]
               for i, key in enumerate(ids)}
    embeddings = {key: vectors[key] for key in reversed(ids)}
    return train, evaluation, embeddings


def align(frame, values):
    """Return a canonical ID-indexed table; never align on pandas input index."""
    return pd.DataFrame(values, index=pd.Index(frame.id.tolist(), name="id")).sort_index()


def _run(train, evaluation, embeddings):
    def evaluate(head, X, frame):
        pd.testing.assert_frame_equal(frame, evaluation)
        np.testing.assert_array_equal(head.fit_y_, train.target.to_numpy())
        assert head.random_state == SEED
        return {"synthetic_probe_count": len(X)}

    return run_embedding_feature_ablation(
        train, evaluation, embeddings, target_col="target", evaluator=evaluate,
        head=DeterministicHead(), seed=SEED)


def run_example():
    train, evaluation, embeddings = make_fixture()
    before = train.copy(deep=True), evaluation.copy(deep=True), deepcopy(embeddings)
    baseline = _run(train, evaluation, embeddings)
    cases, comparisons = [], []
    for shuffle_train, shuffle_eval, shuffle_mapping in product((False, True), repeat=3):
        tr = train.iloc[[4, 1, 5, 0, 3, 2]].copy() if shuffle_train else train.copy()
        ev = evaluation.iloc[[2, 0, 3, 1]].copy() if shuffle_eval else evaluation.copy()
        mapping = dict(reversed(list(embeddings.items()))) if shuffle_mapping else deepcopy(embeddings)
        result = _run(tr, ev, mapping)
        assert tuple(result.variants) == VARIANTS
        assert result.source_vocabulary == baseline.source_vocabulary
        for name, variant in result.variants.items():
            ref = baseline.variants[name]
            assert variant.feature_names == ref.feature_names
            assert variant.diagnostic_only == (name == VARIANTS[-1])
            for frame, matrix, base_frame, base_matrix in (
                (tr, variant.train_features, train, ref.train_features),
                (ev, variant.eval_features, evaluation, ref.eval_features),
            ):
                actual, expected = align(frame, matrix), align(base_frame, base_matrix)
                np.testing.assert_allclose(actual, expected, atol=ATOL, rtol=0)
                # Independent oracle for the ID -> embedding prefix.
                np.testing.assert_array_equal(matrix[:, :3], [embeddings[key] for key in frame.id])
            np.testing.assert_array_equal(variant.head.fit_X_, variant.train_features)
            pred = align(ev, variant.head.predict(variant.eval_features))
            ref_pred = align(evaluation, ref.head.predict(ref.eval_features))
            pd.testing.assert_frame_equal(pred, ref_pred)
            probability = align(ev, variant.head.predict_proba(variant.eval_features))
            ref_probability = align(evaluation, ref.head.predict_proba(ref.eval_features))
            np.testing.assert_allclose(probability, ref_probability, atol=ATOL, rtol=0)
            np.testing.assert_array_equal(variant.head.classes_, ref.head.classes_)
            comparisons.append({"train_permuted": shuffle_train, "eval_permuted": shuffle_eval,
                                "mapping_permuted": shuffle_mapping, "variant": name,
                                "max_probability_delta": float(np.abs(probability - ref_probability).to_numpy().max())})
        cases.append({"train": tr, "evaluation": ev, "mapping": mapping, "result": result})

    # Deliberately WRONG join: discard keys, zip mapping values to row positions.
    ids = train.id.tolist() + evaluation.id.tolist()
    positional = dict(zip(ids, deepcopy(list(embeddings.values()))))
    broken = _run(train, evaluation, positional)
    witnesses = []
    for name in VARIANTS:
        good, bad = baseline.variants[name], broken.variants[name]
        changed_features = np.any(np.abs(good.eval_features - bad.eval_features) > ATOL, axis=1)
        changed_predictions = good.head.predict(good.eval_features) != bad.head.predict(bad.eval_features)
        wrong_ids = evaluation.id[changed_features].tolist()
        assert wrong_ids
        witnesses.append({"variant": name, "wrong_feature_ids": wrong_ids,
                          "changed_prediction_ids": evaluation.id[changed_predictions].tolist()})
    pd.testing.assert_frame_equal(train, before[0])
    pd.testing.assert_frame_equal(evaluation, before[1])
    assert embeddings == before[2]
    payload = {"train": train.reset_index().to_dict("records"),
               "evaluation": evaluation.reset_index().to_dict("records"),
               "embedding_items": list(embeddings.items())}
    digest = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    report = {"task_id": "AP353", "seed": SEED, "atol": ATOL, "rtol": 0,
              "n_train": len(train), "n_eval": len(evaluation), "conditions": len(cases),
              "variant_comparisons": len(comparisons), "fixture_sha256": digest,
              "comparisons": comparisons, "negative_control": witnesses,
              "inputs_unchanged": True, "usage": None, "cost_usd": None,
              "limitation": "Synthetic ID alignment only; no real held-out AUC/APGR or embedding quality claim."}
    return {"report": report, "fixture": payload, "baseline": baseline, "cases": cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    run = run_example()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for name in ("fixture", "report"):
        path = args.output_dir / f"{name}.json"
        path.write_text(json.dumps(run[name], ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        manifest[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (args.output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(run["report"], ensure_ascii=False))


if __name__ == "__main__":
    main()
