"""AP298: synthetic-only winner selection negative control, never held-out IO."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import pickle
import socket
import sys
import unicodedata
from unittest.mock import patch

import numpy as np
import pandas as pd
from sklearn.tree import DecisionTreeClassifier

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from eval.ablation import run_feature_ablation

DATA_SEED = 298
FIT_SEED = 17
# Order is the preregistered tie-break; no tuning after observing metrics.
VARIANTS = (("x_stump", ("x",), 1), ("y_stump", ("y",), 1),
            ("xy_stump", ("x", "y"), 1), ("xy_depth3", ("x", "y"), 3))


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      allow_nan=False, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


@contextmanager
def network_blocked():
    def deny(*args, **kwargs):
        raise RuntimeError("AP298 offline: network disabled")
    with patch.object(socket.socket, "connect", deny), patch.object(
        socket.socket, "connect_ex", deny
    ), patch.object(socket, "create_connection", deny), patch.object(socket, "getaddrinfo", deny):
        yield


def make_fixture():
    rng = np.random.default_rng(DATA_SEED)
    frames = []
    for split, n in (("train", 120), ("selection", 13), ("evaluation", 13)):
        X = rng.normal(size=(n, 2))
        gold = np.where(X[:, 0] + X[:, 1] + rng.normal(size=n) > 0, "positive", "negative")
        frames.append(pd.DataFrame({
            "id": [f"synthetic-{split}-{i}" for i in range(n)],
            "group_id": [f"synthetic-{split}-group-{i // 2}" for i in range(n)],
            "question": [f"Synthetic {split} observation {i}" for i in range(n)],
            "x": X[:, 0], "y": X[:, 1], "gold": gold,
        }))
    return tuple(frames)


def validate_splits(frames):
    normalize = lambda x: " ".join(unicodedata.normalize("NFC", x).split())
    for frame in frames:
        if frame.empty:
            raise ValueError("Empty synthetic split")
        for col in ("id", "group_id", "question", "gold"):
            if any(not isinstance(x, str) or not x.strip() for x in frame[col]):
                raise ValueError(f"Invalid {col}")
        if frame.id.duplicated().any() or frame.question.map(normalize).duplicated().any():
            raise ValueError("Duplicate ID/content")
        if not np.isfinite(frame[["x", "y"]].to_numpy(dtype=float)).all():
            raise ValueError("Nonfinite features")
    for i, left in enumerate(frames):
        for right in frames[i + 1:]:
            for col in ("id", "group_id", "question"):
                a, b = left[col], right[col]
                if col == "question":
                    a, b = a.map(normalize), b.map(normalize)
                if set(a) & set(b):
                    raise ValueError(f"Split overlap: {col}")


class TrainOnlyTree:
    def __init__(self, columns, depth):
        self.columns = list(columns)
        self.head = DecisionTreeClassifier(max_depth=depth, random_state=FIT_SEED)

    def fit(self, frame):
        self.fit_ids = frame.id.tolist()
        self.fit_input_sha256 = digest(frame[["id", *self.columns, "gold"]].to_dict("records"))
        self.head.fit(frame[self.columns].to_numpy(), frame.gold.to_numpy())
        return self

    def predict(self, frame):
        return self.head.predict(frame[self.columns].to_numpy()).tolist()

    def state_hash(self):
        return hashlib.sha256(pickle.dumps(self, protocol=4)).hexdigest()


def select_winner(split_metrics, accessed_split, accessed_ids):
    """Receives only one split's scores; fixed order resolves exact ties."""
    names = [v[0] for v in VARIANTS]
    if set(split_metrics) != set(names) or not all(np.isfinite(v) for v in split_metrics.values()):
        raise ValueError("Expected finite score for every locked variant")
    winner = max(names, key=lambda name: split_metrics[name])
    return {"winner": winner, "accessed_split": accessed_split,
            "accessed_ids": list(accessed_ids), "scores": dict(split_metrics),
            "tie_break": "first in locked VARIANTS order"}


def run_example(train=None, selection=None, evaluation=None):
    with network_blocked():
        if train is None and selection is None and evaluation is None:
            train, selection, evaluation = make_fixture()
        if any(x is None for x in (train, selection, evaluation)):
            raise ValueError("Supply all synthetic components or none")
        frames = tuple(f.copy(deep=True).reset_index(drop=True)
                       for f in (train, selection, evaluation))
        train, selection, evaluation = frames
        validate_splits(frames)
        # Remove ALL held-out targets before invoking shared fitting API.
        pooled = pd.concat([selection, evaluation], ignore_index=True).drop(columns="gold")
        models, predictions = {}, {}

        def factory(name, columns, depth):
            def create():
                models[name] = TrainOnlyTree(columns, depth)
                return models[name]
            return create

        def predict_only(model, frame):
            predictions[next(name for name, obj in models.items() if obj is model)] = model.predict(frame)
            return {"n_predictions": len(frame)}

        api_table = run_feature_ablation(
            train, pooled, {name: factory(name, cols, depth) for name, cols, depth in VARIANTS},
            evaluator=predict_only)
        before = {name: model.state_hash() for name, model in models.items()}
        scores, rows, prediction_ledger = {}, [], []
        offset = 0
        for split, frame in (("selection", selection), ("evaluation", evaluation)):
            scores[split] = {}
            for name, _, _ in VARIANTS:
                pred = predictions[name][offset:offset + len(frame)]
                aligned = [{"id": identity, "prediction": p} for identity, p in zip(frame.id, pred)]
                accuracy = float(np.mean(np.asarray(pred) == frame.gold.to_numpy()))
                scores[split][name] = accuracy
                rows.append({"split": split, "variant": name, "accuracy": accuracy,
                             "n": len(frame), "predictions_sha256": digest(aligned)})
                prediction_ledger.append({"split": split, "variant": name, "rows": aligned})
            offset += len(frame)
        valid = select_winner(scores["selection"], "selection", selection.id)
        invalid = select_winner(scores["evaluation"], "evaluation", evaluation.id)
        for selector, negative in ((valid, False), (invalid, True)):
            selector.update(negative_control=negative,
                            selection_accuracy=scores["selection"][selector["winner"]],
                            evaluation_accuracy=scores["evaluation"][selector["winner"]])
        after = {name: model.state_hash() for name, model in models.items()}
        assert before == after, "Selectors must not mutate/refit classifiers"
        fixture = {split: frame.to_dict("records") for split, frame in
                   zip(("train", "selection", "evaluation"), frames)}
        result = {"task_id": "AP298", "synthetic_only": True,
                  "data_seed": DATA_SEED, "fit_seed": FIT_SEED, "variants": VARIANTS,
                  "fixture": fixture, "fixture_sha256": digest(fixture),
                  "shared_api_table": api_table.to_dict("records"),
                  "metrics": rows, "predictions": prediction_ledger,
                  "fit_ledger": [{"variant": name, "fit_ids": m.fit_ids,
                                  "fit_input_sha256": m.fit_input_sha256,
                                  "state_before_selectors_sha256": before[name],
                                  "state_after_selectors_sha256": after[name]}
                                 for name, m in models.items()],
                  "selectors": {"valid": valid, "negative_control": invalid},
                  "apparent_evaluation_advantage": invalid["evaluation_accuracy"] - valid["evaluation_accuracy"],
                  "cost_usd": None, "usage": None,
                  "warning": "Single synthetic realization, not a universal bias estimate or deployment selection. Evaluation-selected score is contaminated, not independent evidence."}
        canonical(result)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    result = run_example()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    path = args.output_dir / "winner_optimism.json"
    path.write_text(canonical(result) + "\n", encoding="utf-8")
    (args.output_dir / "manifest.json").write_text(canonical({path.name: hashlib.sha256(path.read_bytes()).hexdigest()}) + "\n")
    print(canonical({"selectors": result["selectors"], "apparent_evaluation_advantage": result["apparent_evaluation_advantage"]}))


if __name__ == "__main__":
    main()
