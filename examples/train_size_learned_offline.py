"""Seeded synthetic learning demonstration; never reads project labels or calls APIs."""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path
import re
import unicodedata

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from eval.ablation import run_train_size_ablation
from examples.train_size_manifest_offline import canonical_json, content_hash
from src.routers.base import Router

SEED = 42
FRACTIONS = (0.1, 0.25, 0.5, 1.0)
TIERS = ("local", "flash", "pro")
FEATURE_PATTERN = re.compile(r"x=([-+\d.]+) y=([-+\d.]+) z=([-+\d.]+)$")


def normalized_question(question):
    return " ".join(unicodedata.normalize("NFKC", question).casefold().split())


def features(questions):
    """Parse only toy coordinates, not identity/split/targets or a score lookup."""
    values = []
    for question in questions:
        match = FEATURE_PATTERN.search(question)
        if match is None:
            raise ValueError("Expected synthetic x/y/z coordinates")
        values.append([float(value) for value in match.groups()])
    matrix = np.asarray(values, dtype=float).reshape(-1, 3)
    if not np.isfinite(matrix).all():
        raise ValueError("Features must be finite")
    return matrix


def build_fixture(seed=SEED):
    """Every group contains all eight sign patterns, hence both classes/head.

    Split-specific text plus independently drawn jitter makes questions distinct;
    the three correctness targets are synthetic linear rules, not routing labels.
    """
    rng = np.random.default_rng(seed)
    frames = []
    for split, groups in (("train", 20), ("evaluation", 6)):
        rows = []
        for group in range(groups):
            for row, signs in enumerate(itertools.product((-1, 1), repeat=3)):
                xyz = np.round(np.array(signs) + rng.uniform(-0.08, 0.08, 3), 6)
                x, y, z = xyz
                rows.append({
                    "id": f"synthetic-{split}-{group:02d}-{row}",
                    "group_id": f"{split}-{group:02d}",
                    "question": (f"Synthetic {split} specimen {group}-{row}: "
                                 f"x={x:.6f} y={y:.6f} z={z:.6f}"),
                    "source": "synthetic", "split": f"synthetic_{split}",
                    "correct_local": bool(x > 0),
                    "correct_flash": bool(x + y > -1),
                    "correct_pro": bool(x + y + z > -2),
                    # Illustrative cost units only, not actual provider prices.
                    "cost_local": 0.1, "cost_flash": 0.4, "cost_pro": 1.0,
                })
        frames.append(pd.DataFrame(rows))
    return tuple(frames)


def validate_scope(train, evaluation):
    for column in ("id", "group_id", "question"):
        left, right = train[column], evaluation[column]
        if column == "question":
            left, right = left.map(normalized_question), right.map(normalized_question)
        if set(left) & set(right):
            raise ValueError(f"Train/evaluation overlap: {column}")
    for frame in (train, evaluation):
        if frame.id.duplicated().any() or frame.question.map(normalized_question).duplicated().any():
            raise ValueError("Duplicate synthetic ID or normalized question")


class LearnedRouter(Router):
    """Three independent binary sklearn heads, newly fitted for every subset."""

    def __init__(self, captures=None, *, seed=SEED):
        self.captures = captures if captures is not None else []
        self.seed = seed
        self.heads = []

    def fit(self, train_df):
        matrix = features(train_df.question.tolist())
        self.heads = []
        counts = {}
        for tier in TIERS:
            target = train_df[f"correct_{tier}"].to_numpy(dtype=int)
            if set(target) != {0, 1}:
                raise ValueError(f"Both classes required for {tier}")
            head = make_pipeline(StandardScaler(), LogisticRegression(
                C=1.0, solver="lbfgs", max_iter=1000, random_state=self.seed))
            head.fit(matrix, target)
            self.heads.append(head)
            counts[tier] = {str(label): int((target == label).sum()) for label in (0, 1)}
        self.capture = {
            "seed": self.seed, "ids": train_df.id.tolist(),
            "group_ids": train_df.group_id.drop_duplicates().tolist(),
            "members": train_df[["id", "group_id"]].to_dict("records"),
            "fit_input_sha256": content_hash(train_df.to_dict("records")),
            "class_counts": counts,
            "coefficients": [head[-1].coef_.tolist() for head in self.heads],
            "intercepts": [head[-1].intercept_.tolist() for head in self.heads],
        }
        self.captures.append(self.capture)
        return self

    def predict_proba(self, questions):
        if len(self.heads) != 3:
            raise ValueError("Fit all three heads before prediction")
        questions = list(questions)
        matrix = features(questions)
        scores = np.column_stack([head.predict_proba(matrix)[:, 1] for head in self.heads])
        self.capture["prediction_questions_sha256"] = content_hash(questions)
        self.capture["heldout_probabilities"] = scores.tolist()
        return scores


def run_example(output_dir=None, *, seed=SEED):
    train, evaluation = build_fixture(seed)
    validate_scope(train, evaluation)
    captures = []
    results = run_train_size_ablation(
        train, evaluation, lambda: LearnedRouter(captures, seed=seed),
        fractions=FRACTIONS, seed=seed,
    )
    records = json.loads(results.to_json(orient="records", double_precision=15))
    evaluation_records = evaluation.to_dict("records")
    evaluation_hash = content_hash(evaluation_records)
    manifests = [{**capture, "fraction": result["fraction"],
                  "n_train_rows": result["n_train_rows"],
                  "n_train_groups": result["n_train_groups"],
                  "evaluation_ids": evaluation.id.tolist(),
                  "evaluation_input_sha256": evaluation_hash}
                 for capture, result in zip(captures, records, strict=True)]
    report = {
        "schema_version": 1, "synthetic_only": True, "seed": seed,
        "training": "three independently fitted sklearn LogisticRegression heads per fraction",
        "label": "synthetic_learning_demo_not_real_quality_or_label_budget_recommendation",
        "metric_evaluator": "eval.ablation default evaluator unchanged; fixed grid 0..1 step .05",
        "cost_basis": "illustrative synthetic units, not provider pricing or billing",
        "billed_cost_usd": None, "api_usage_tokens": None,
        "hash_contract": "SHA256 UTF-8 sorted-key compact JSON, ordered rows",
        "fixture": {"train": train.to_dict("records"), "evaluation": evaluation_records},
        "train_input_sha256": content_hash(train.to_dict("records")),
        "evaluation_input_sha256": evaluation_hash,
        "manifests": manifests, "results": records,
    }
    payload = canonical_json(report) + "\n"
    if output_dir is not None:
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "learned_ablation.json").write_text(payload, encoding="utf-8")
        results.to_csv(directory / "metrics.csv", index=False, na_rep="unknown")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    print(canonical_json(run_example(args.output_dir, seed=args.seed)))


if __name__ == "__main__":
    main()
