"""AP107: synthetic controlled ablation -> ID-paired whole-group bootstrap."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import unicodedata

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.benchmark_paired import compare_paired_benchmarks
from eval.feature_ablation import run_embedding_feature_ablation

SEED = 107


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def normalize_question(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def make_fixture():
    """Owned toy fixture; vectors depend on ID, never on gold or fitted models."""
    frames = []
    for split, numbers, groups in (
        ("train", range(10, 34), [f"train-g{i // 2}" for i in range(24)]),
        ("eval", range(70, 82), ["eval-g0"] + ["eval-g1"] * 2
         + ["eval-g2"] * 3 + ["eval-g3"] * 6),
    ):
        records = []
        for i, (number, group) in enumerate(zip(numbers, groups)):
            proof = i % 2 == 1
            records.append({
                "id": f"{split}-{number}", "group_id": group,
                "question": (f"Chứng minh x^{number} > 0."
                             if proof else f"Tính {number}+2?"),
                "source": f"toy_{i % 2}", "gold": "toy_B" if proof else "toy_A",
                "split": split, "review_status": "not_reviewed",
            })
        frames.append(pd.DataFrame(records))
    train, evaluation = frames
    embeddings = {}
    for identity in pd.concat(frames).id:
        vector_seed = int.from_bytes(hashlib.sha256(f"AP107:{identity}".encode()).digest()[:8], "big")
        embeddings[identity] = np.random.default_rng(vector_seed).normal(size=4).tolist()
    return train, evaluation, embeddings


def run_example(train=None, evaluation=None, embeddings=None, *, seed=SEED, n_bootstrap=1000):
    if train is None and evaluation is None and embeddings is None:
        train, evaluation, embeddings = make_fixture()
    if train is None or evaluation is None or embeddings is None:
        raise ValueError("Supply all fixture components or none")
    # Canonical ordering also makes classifier fitting independent of input row order.
    train = train.sort_values("id").reset_index(drop=True).copy()
    evaluation = evaluation.sort_values("id").reset_index(drop=True).copy()
    if set(train.question.map(normalize_question)) & set(evaluation.question.map(normalize_question)):
        raise ValueError("Normalized synthetic question overlap")
    fixture = {"train": train.to_dict("records"), "eval": evaluation.to_dict("records"),
               "embeddings": {key: list(embeddings[key]) for key in sorted(embeddings)}}
    observed = []

    def evaluate(head, X, frame):
        predictions = head.predict(X)
        records = [{"id": row.id, "group": row.group_id, "prediction": str(prediction),
                    "gold": row.gold, "correct": bool(prediction == row.gold), "cost_usd": None}
                   for row, prediction in zip(frame.itertuples(index=False), predictions)]
        observed.append(records)
        return {"accuracy": float(np.mean([row["correct"] for row in records])),
                "cost_usd": None}

    # The existing helper owns classifier construction, cloning and preprocessing.
    result = run_embedding_feature_ablation(train, evaluation, embeddings,
        target_col="gold", evaluator=evaluate, seed=seed)
    outcomes = dict(zip(result.variants, observed))
    left, right = outcomes["embedding_only"], outcomes["embedding_manual"]
    comparisons = {name: compare_paired_benchmarks(left, rows, seed=seed, n_bootstrap=n_bootstrap)
                   for name, rows in outcomes.items() if name != "embedding_only"}
    # Reuse actual outcomes on deliberately disjoint reporting populations: a
    # difference of their marginal accuracies is not a paired treatment contrast.
    half = len(left) // 2
    left_subset, right_subset = left[:half], right[half:]
    unpaired = compare_paired_benchmarks(left_subset, right_subset, seed=seed, n_bootstrap=n_bootstrap)
    marginal = lambda rows: float(np.mean([row["correct"] for row in rows])) if rows else None
    left_accuracy, right_accuracy = marginal(left_subset), marginal(right_subset)
    report = {
        "task_id": "AP107", "fixture_sha256": digest(fixture), "seed": seed,
        "warning": "SYNTHETIC diagnostic CI; not a real router benchmark or population quality claim",
        "n_train": len(train), "n_eval": len(evaluation),
        "n_train_groups": int(train.group_id.nunique()),
        "n_eval_groups": int(evaluation.group_id.nunique()),
        "eval_group_sizes": evaluation.groupby("group_id").size().to_dict(),
        "embedding_dimensions": 4, "cost_usd": None, "usage": None,
        "source_variant_diagnostic_only": True, "real_feature_ablation": "pending",
        "comparisons": comparisons,
        "marginal_pitfall": {"left_accuracy": left_accuracy, "right_accuracy": right_accuracy,
            "naive_difference": right_accuracy - left_accuracy if left_accuracy is not None and right_accuracy is not None else None,
            "paired_result": unpaired,
            "explanation": "Disjoint IDs: marginal subtraction compares different populations, not paired effects. "
                           "On identical complete IDs the point differences agree, but marginal accuracies "
                           "alone cannot recover paired covariance or whole-group uncertainty."},
    }
    return {"fixture": fixture, "outcomes": outcomes, "report": report,
            "ablation": result}


def write_artifacts(output_dir, run):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    payloads = {"fixture.json": run["fixture"], "outcomes.json": run["outcomes"],
                "comparison.json": run["report"]}
    for name, value in payloads.items():
        (output_dir / name).write_text(canonical_json(value) + "\n", encoding="utf-8")
    manifest = {name: hashlib.sha256((output_dir / name).read_bytes()).hexdigest() for name in payloads}
    (output_dir / "manifest.json").write_text(canonical_json(manifest) + "\n", encoding="utf-8")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    run = run_example()
    write_artifacts(args.output_dir, run)
    print(canonical_json(run["report"]))


if __name__ == "__main__":
    main()
