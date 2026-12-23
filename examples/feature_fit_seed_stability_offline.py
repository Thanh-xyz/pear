"""AP216: fixed-fixture, paired training-seed feature ablation; no network."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import socket
import sys
from unittest.mock import patch

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from examples.feature_ablation_paired_offline import make_fixture, normalize_question
from src.features import FEATURE_COLUMNS, extract_question_features

SEEDS = (11, 23, 37, 53, 71)  # Locked before observing any evaluation metric.
CONFIGS = ("embedding_only", "embedding_manual", "embedding_manual_source")
HEAD_PARAMS = {"n_estimators": 13, "max_depth": 3, "max_features": "sqrt",
               "bootstrap": True, "n_jobs": 1}


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      allow_nan=False, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


@contextmanager
def network_blocked():
    def deny(*args, **kwargs):
        raise RuntimeError("AP216 offline: network disabled")
    with patch.object(socket.socket, "connect", deny), patch.object(
        socket.socket, "connect_ex", deny
    ), patch.object(socket, "create_connection", deny), patch.object(socket, "getaddrinfo", deny):
        yield


class RecordingForest(RandomForestClassifier):
    """Record actual arrays passed to the real sklearn fit implementation."""

    def fit(self, X, y, sample_weight=None):
        self.fit_X_ = np.array(X, copy=True)
        self.fit_y_ = np.array(y, copy=True)
        self.fit_calls_ = getattr(self, "fit_calls_", 0) + 1
        return super().fit(X, y, sample_weight=sample_weight)


def prepare_features(train, evaluation, embeddings):
    for frame in (train, evaluation):
        for col in ("id", "group_id", "question", "source"):
            if frame.empty or any(not isinstance(x, str) or not x.strip() for x in frame[col]):
                raise ValueError(f"Invalid {col}")
        if frame.id.duplicated().any() or frame.question.map(normalize_question).duplicated().any():
            raise ValueError("Duplicate ID/content")
    for col in ("id", "group_id", "question"):
        a, b = train[col], evaluation[col]
        if col == "question":
            a, b = a.map(normalize_question), b.map(normalize_question)
        if set(a) & set(b):
            raise ValueError(f"Train/eval overlap: {col}")
    if any(not isinstance(x, str) or not x for x in train.gold) or train.gold.nunique() < 2:
        raise ValueError("Training requires at least two string classes")
    vectors = [np.asarray(embeddings[key], dtype=float) for key in [*train.id, *evaluation.id]]
    if any(x.ndim != 1 or x.size == 0 or not np.isfinite(x).all() for x in vectors):
        raise ValueError("Invalid embedding")
    matrix = np.stack(vectors)
    scaler = StandardScaler()
    manual_train = scaler.fit_transform(extract_question_features(train.question))
    manual_eval = scaler.transform(extract_question_features(evaluation.question))
    vocab = sorted(set(train.source))
    source = lambda frame: np.asarray([[float(x == v) for v in vocab] for x in frame.source])
    train_blocks = (matrix[:len(train)], manual_train, source(train))
    eval_blocks = (matrix[len(train):], manual_eval, source(evaluation))
    name_blocks = ([f"embedding_{i}" for i in range(matrix.shape[1])],
                   [f"manual:{x}" for x in FEATURE_COLUMNS], [f"source:{x}" for x in vocab])
    prepared = {}
    for i, config in enumerate(CONFIGS, 1):
        X, Z = np.concatenate(train_blocks[:i], axis=1), np.concatenate(eval_blocks[:i], axis=1)
        X.setflags(write=False)
        Z.setflags(write=False)
        prepared[config] = (X, Z, sum(name_blocks[:i], []))
    return prepared, {"source_vocabulary": vocab, "manual_mean": scaler.mean_.tolist(),
                      "manual_scale": scaler.scale_.tolist()}


def _run(train, evaluation, embeddings, seeds, configs):
    if len(seeds) < 5 or len(set(seeds)) != len(seeds) or any(type(s) is not int or s < 0 for s in seeds):
        raise ValueError("Require at least five unique nonnegative integer seeds")
    if len(configs) != len(CONFIGS) or set(configs) != set(CONFIGS):
        raise ValueError("Require each locked configuration exactly once")
    train = train.sort_values("id").reset_index(drop=True).copy(deep=True)
    evaluation = evaluation.sort_values("id").reset_index(drop=True).copy(deep=True)
    fixture = {"train": train.to_dict("records"), "eval": evaluation.to_dict("records"),
               "embeddings": {key: list(embeddings[key]) for key in sorted(embeddings)}}
    prepared, preprocessing = prepare_features(train, evaluation, embeddings)
    membership = {split: frame[["id", "group_id", "question"]].to_dict("records")
                  for split, frame in (("train", train), ("eval", evaluation))}
    metrics, predictions, fits = [], [], []
    for seed in seeds:
        for config in configs:
            X, Z, names = prepared[config]
            head = RecordingForest(random_state=seed, **HEAD_PARAMS)
            # Evaluation targets are deliberately absent from fit and predict.
            head.fit(X.copy(), train.gold.to_numpy(copy=True))
            predicted = head.predict(Z.copy()).tolist()
            fit_input = {"X": head.fit_X_.tolist(), "y": head.fit_y_.tolist(),
                         "train_ids": train.id.tolist(), "feature_names": names}
            fits.append({"seed": seed, "config": config, "head": "RandomForestClassifier",
                         "parameters": head.get_params(), "fit_calls": head.fit_calls_,
                         "fit_inputs": fit_input, "fit_input_sha256": digest(fit_input),
                         "eval_features_sha256": digest(Z.tolist()),
                         "membership_sha256": digest(membership)})
            predictions.extend({"seed": seed, "config": config, "id": identity,
                                "prediction": prediction}
                               for identity, prediction in zip(evaluation.id, predicted))
            metrics.append({"seed": seed, "config": config,
                            "accuracy": float(np.mean(np.asarray(predicted) == evaluation.gold.to_numpy()))})
    metrics = pd.DataFrame(metrics).sort_values(["seed", "config"]).to_dict("records")
    table = pd.DataFrame(metrics).pivot(index="seed", columns="config", values="accuracy").sort_index()
    deltas, summaries = [], []
    for config in CONFIGS[1:]:
        values = (table[config] - table[CONFIGS[0]]).tolist()
        deltas.extend({"seed": int(seed), "config": config, "baseline": CONFIGS[0], "delta_accuracy": value}
                      for seed, value in zip(table.index, values))
        signs = [int(np.sign(v)) for v in values if v != 0]
        summaries.append({"config": config, "mean": float(np.mean(values)),
                          "min": min(values), "max": max(values),
                          "positive": sum(v > 0 for v in values), "zero": values.count(0.0),
                          "negative": sum(v < 0 for v in values),
                          "sign_changes_nonzero_sorted_seed": sum(a != b for a, b in zip(signs, signs[1:]))})
    metric_summary = [{"config": c, "mean": float(table[c].mean()),
                       "min": float(table[c].min()), "max": float(table[c].max())} for c in CONFIGS]
    return {"task_id": "AP216", "fixture": fixture, "fixture_sha256": digest(fixture),
            "membership": membership, "membership_sha256": digest(membership),
            "preprocessing": preprocessing, "seeds": sorted(seeds), "configs": list(CONFIGS),
            "metrics": metrics, "metric_summary": metric_summary,
            "paired_deltas": sorted(deltas, key=lambda x: (x["seed"], x["config"])),
            "delta_summary": summaries,
            "predictions": sorted(predictions, key=lambda x: (x["seed"], x["config"], x["id"])),
            "fit_manifest": sorted(fits, key=lambda x: (x["seed"], x["config"])),
            "cost_usd": None, "usage": None, "source_variant_diagnostic_only": True,
            "warning": "Synthetic fixed-data training-seed sensitivity, not independent datasets or a population CI; real held-out ablation pending."}


def run_example(train=None, evaluation=None, embeddings=None, *, seeds=SEEDS, configs=CONFIGS):
    with network_blocked():
        if train is None and evaluation is None and embeddings is None:
            train, evaluation, embeddings = make_fixture()
        if train is None or evaluation is None or embeddings is None:
            raise ValueError("Supply all fixture components or none")
        result = _run(train, evaluation, embeddings, tuple(seeds), tuple(configs))
        canonical(result)  # Strict finite JSON contract, also for programmatic callers.
        return result


def write_artifacts(output_dir, result):
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "stability.json"
    path.write_text(canonical(result) + "\n", encoding="utf-8")
    manifest = {"stability.json": hashlib.sha256(path.read_bytes()).hexdigest()}
    (directory / "manifest.json").write_text(canonical(manifest) + "\n", encoding="utf-8")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    result = run_example()
    write_artifacts(args.output_dir, result)
    print(canonical({"fixture_sha256": result["fixture_sha256"], "delta_summary": result["delta_summary"]}))


if __name__ == "__main__":
    main()
