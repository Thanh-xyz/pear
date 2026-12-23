"""AP165: synthetic source-only negative control with one fit per variant."""
from __future__ import annotations

import argparse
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

SEED = 165


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


class RecordingLogisticRegression(LogisticRegression):
    """Real fitted classifier recording the exact fit inputs, not a predictor stub."""

    def fit(self, X, y, sample_weight=None):
        self.fit_calls_ = getattr(self, "fit_calls_", 0) + 1
        self.fit_X_ = np.array(X, copy=True)
        self.fit_y_ = np.array(y, copy=True)
        return super().fit(X, y, sample_weight=sample_weight)


def make_fixture():
    """Source perfectly predicts toy targets; other features are uninformative.

    Constant vectors are deliberately synthetic, not encoder output. Train/eval
    differ in IDs, groups and literal content, never in target semantics.
    """
    frames = []
    for split, prefix, count in (("train", "a", 24), ("eval", "b", 8)):
        frames.append(pd.DataFrame([{
            "id": f"{split}-{i:02}", "group_id": f"{split}-group-{i:02}",
            "question": f"Synthetic item {prefix}{chr(97 + i)}?",
            "source": f"toy_source_{i % 2}", "target": f"toy_class_{i % 2}",
        } for i in range(count)]))
    embeddings = {identity: [0.0, 0.0] for frame in frames for identity in frame.id}
    return *frames, embeddings


def source_intervention_features(ablation, evaluation, sources):
    """Reuse frozen matrices; replace ONLY the train-vocabulary one-hot block.

    Mirrors shared module contract: unknown nonempty strings -> all-zero;
    missing/null/blank/non-string source -> ValueError. No fit or transform.
    """
    sources = list(sources)
    if len(sources) != len(evaluation) or not sources or any(
        not isinstance(source, str) or not source.strip() for source in sources
    ):
        raise ValueError("source must contain nonempty strings for every eval ID")
    vocabulary = ablation.source_vocabulary
    block = np.asarray([[float(source == known) for known in vocabulary]
                        for source in sources])
    matrices = {}
    for name, variant in ablation.variants.items():
        matrix = variant.eval_features.copy()
        if variant.diagnostic_only:
            matrix[:, -len(vocabulary):] = block
        matrices[name] = matrix
    return matrices


def run_example(*, seed=SEED):
    train, evaluation, embeddings = make_fixture()
    fixture = {"train": train.to_dict("records"), "eval": evaluation.to_dict("records"),
               "embeddings": embeddings}
    ablation = run_embedding_feature_ablation(
        train, evaluation, embeddings, target_col="target", seed=seed,
        head=RecordingLogisticRegression(max_iter=1000),
        evaluator=lambda head, X, frame: {
            "accuracy": float(np.mean(head.predict(X) == frame.target.to_numpy()))},
    )
    frozen_before = pickle.dumps(ablation)
    # Odd cyclic shift of alternating sources: genuine bijection, every source changes.
    shift = int(np.random.default_rng(seed).choice(np.arange(1, len(evaluation), 2)))
    permutation = np.roll(np.arange(len(evaluation)), shift)
    permuted = evaluation.copy(deep=True)
    permuted["source"] = evaluation.source.to_numpy()[permutation]
    matrices = source_intervention_features(ablation, evaluation, permuted.source)
    paired, metrics = [], []
    for name, variant in ablation.variants.items():
        before = variant.head.predict(variant.eval_features)
        after = variant.head.predict(matrices[name])
        correct_before = before == evaluation.target.to_numpy()
        correct_after = after == evaluation.target.to_numpy()
        for i, row in enumerate(evaluation.itertuples(index=False)):
            paired.append({"variant": name, "id": row.id, "group_id": row.group_id,
                "target": row.target, "source_before": row.source,
                "source_after": permuted.source.iloc[i],
                "prediction_before": str(before[i]), "prediction_after": str(after[i]),
                "changed": bool(before[i] != after[i]),
                "correct_before": bool(correct_before[i]), "correct_after": bool(correct_after[i]),
                "delta_correct": int(correct_after[i]) - int(correct_before[i])})
        metrics.append({"variant": name, "n_eval": len(evaluation),
            "accuracy_before": float(correct_before.mean()),
            "accuracy_after": float(correct_after.mean()),
            "delta_accuracy": float(correct_after.mean() - correct_before.mean()),
            "changed_predictions": int(np.sum(before != after)),
            "fit_calls": variant.head.fit_calls_,
            "fit_ids": train.id.tolist(), "diagnostic_only": variant.diagnostic_only})
    frozen_after = pickle.dumps(ablation)
    if frozen_before != frozen_after:
        raise AssertionError("Source intervention mutated fitted state")
    report = {"task_id": "AP165", "seed": seed, "n_train": len(train),
        "n_eval": len(evaluation), "fixture_sha256": digest(fixture),
        "eval_ids_before": evaluation.id.tolist(), "eval_ids_after": permuted.id.tolist(),
        "eval_invariants_sha256": digest(evaluation.drop(columns="source").to_dict("records")),
        "permuted_eval_invariants_sha256": digest(permuted.drop(columns="source").to_dict("records")),
        "source_donor_ids": evaluation.id.iloc[permutation].tolist(),
        "source_vocabulary": list(ablation.source_vocabulary),
        "fitted_state_unchanged": frozen_before == frozen_after,
        "fitted_state_sha256": hashlib.sha256(frozen_before).hexdigest(),
        "metrics": metrics, "paired_sha256": digest(paired),
        "usage": None, "cost_usd": None,
        "warning": "SYNTHETIC source shortcut sensitivity only; no real-data, LOSO, threshold or routing-label conclusion."}
    return {"fixture": fixture, "permuted_eval": permuted, "paired": pd.DataFrame(paired),
            "report": report, "ablation": ablation, "intervened_features": matrices}


def write_artifacts(output_dir, run):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    payloads = {"fixture.json": run["fixture"], "report.json": run["report"],
                "paired.json": run["paired"].to_dict("records"),
                "permuted_eval.json": run["permuted_eval"].to_dict("records")}
    for name, value in payloads.items():
        (output_dir / name).write_text(canonical_json(value) + "\n", encoding="utf-8")
    run["paired"].to_csv(output_dir / "paired.csv", index=False)
    manifest = {name: hashlib.sha256((output_dir / name).read_bytes()).hexdigest()
                for name in [*payloads, "paired.csv"]}
    (output_dir / "manifest.json").write_text(canonical_json(manifest) + "\n", encoding="utf-8")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    run = run_example(seed=args.seed)
    write_artifacts(args.output_dir, run)
    print(canonical_json(run["report"]))


if __name__ == "__main__":
    main()
