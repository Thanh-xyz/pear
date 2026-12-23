"""AP205: predeclared synthetic train-size x target-noise stress test, offline."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import unicodedata

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SEED = 205
TRAIN_GROUP_COUNTS = (2, 5, 10, 20)
NOISE_RATES = (0.0, 0.25, 0.5)
LABELS = ("toy_negative", "toy_positive")
PATTERN = re.compile(r"x=([-+\d.]+) y=([-+\d.]+)$")


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def make_fixture(seed=SEED):
    """Balanced groups, independent coordinates and disjoint literal content."""
    rng = np.random.default_rng(seed)
    frames = []
    for split, groups in (("train", 20), ("eval", 6)):
        rows = []
        for group in range(groups):
            for item in range(8):
                x = (-1 if item % 2 == 0 else 1) + rng.uniform(-0.35, 0.35)
                y = rng.uniform(-1, 1)
                rows.append({
                    "id": f"synthetic-{split}-{group}-{item}",
                    "group_id": f"synthetic-{split}-group-{group}",
                    "question": f"Synthetic {split} {group}/{item}: x={x:.6f} y={y:.6f}",
                    "target": LABELS[int(x > 0)],
                })
        frames.append(pd.DataFrame(rows))
    return tuple(frames)


def features(questions):
    rows = []
    for question in questions:
        match = PATTERN.search(question)
        if match is None:
            raise ValueError("Expected synthetic coordinates")
        rows.append([float(value) for value in match.groups()])
    matrix = np.asarray(rows, dtype=float).reshape(-1, 2)
    if not np.isfinite(matrix).all():
        raise ValueError("Nonfinite features")
    return matrix


def validate_scope(train, evaluation):
    def normalized(value):
        return " ".join(unicodedata.normalize("NFKC", value).casefold().split())

    for frame in (train, evaluation):
        if frame.empty or frame[["id", "group_id", "question", "target"]].isna().any().any():
            raise ValueError("Empty or missing fixture fields")
        if not set(frame.target) <= set(LABELS):
            raise ValueError("Expected toy labels")
        if frame.id.duplicated().any() or frame.question.map(normalized).duplicated().any():
            raise ValueError("Duplicate fixture identity/content")
    for column in ("id", "group_id", "question"):
        left, right = train[column], evaluation[column]
        if column == "question":
            left, right = left.map(normalized), right.map(normalized)
        if set(left) & set(right):
            raise ValueError(f"Train/eval overlap: {column}")


def fit_classifier(matrix, targets, *, seed):
    """A fresh scaler and actual fitted classifier in every factorial cell."""
    model = make_pipeline(StandardScaler(), LogisticRegression(
        C=1.0, solver="lbfgs", max_iter=1000, random_state=seed))
    model.fit(matrix, targets)
    return model


def fitted_state(model):
    scaler, head = model.steps[0][1], model.steps[1][1]
    return {"mean": scaler.mean_.tolist(), "scale": scaler.scale_.tolist(),
            "variance": scaler.var_.tolist(), "classes": head.classes_.tolist(),
            "coef": head.coef_.tolist(), "intercept": head.intercept_.tolist(),
            "iterations": head.n_iter_.tolist()}


def build_plan(train, evaluation, seed):
    """All membership, perturbations and eval identity locked BEFORE any fit.

    Within each class, fixed seeded donor order gives nested noise sets. Flip
    floor(rate * class_count) labels/class; report actual count, not just rate.
    This symmetric class-stratified flip preserves both training classes.
    """
    rng = np.random.default_rng(seed)
    groups = rng.permutation(train.group_id.drop_duplicates()).tolist()
    cells = []
    for count in TRAIN_GROUP_COUNTS:
        subset = train.loc[train.group_id.isin(groups[:count])].copy(deep=True)
        if len(subset.group_id.unique()) != count or set(subset.target) != set(LABELS):
            raise ValueError("Insufficient groups or both training classes missing")
        order = {label: rng.permutation(subset.index[subset.target == label]).tolist()
                 for label in LABELS}
        for rate in NOISE_RATES:
            perturbed = subset.copy(deep=True)
            selected = {index for label in LABELS
                        for index in order[label][:int(rate * len(order[label]))]}
            changes = []
            for index in subset.index:
                if index not in selected:
                    continue
                before = subset.loc[index].to_dict()
                after = {**before, "target": LABELS[1 - LABELS.index(before["target"])]}
                perturbed.loc[index, "target"] = after["target"]
                changes.append({"id": before["id"], "before": before, "after": after,
                                "before_sha256": digest(before), "after_sha256": digest(after)})
            cells.append({"n_train_groups": count, "n_train": len(subset),
                "noise_rate": rate, "n_changed_labels": len(changes),
                "actual_noise_rate": len(changes) / len(subset),
                "train_ids": subset.id.tolist(), "changes": changes,
                "clean_train_sha256": digest(subset.to_dict("records")),
                "fit_rows": perturbed.to_dict("records"),
                "fit_rows_sha256": digest(perturbed.to_dict("records"))})
    return {"seed": seed, "train_group_counts": list(TRAIN_GROUP_COUNTS),
            "noise_rates": list(NOISE_RATES), "cells": cells,
            "evaluation_ids": evaluation.id.tolist(),
            "evaluation_sha256": digest(evaluation.to_dict("records")),
            "evaluation_features_sha256": digest(features(evaluation.question).tolist())}


def run_fixture(train, evaluation, *, seed=SEED):
    train, evaluation = train.copy(deep=True), evaluation.copy(deep=True)
    validate_scope(train, evaluation)
    # Normalize indexing without changing records; indices are not features.
    train = train.reset_index(drop=True)
    plan = build_plan(train, evaluation, seed)
    plan_hash = digest(plan)
    eval_matrix = features(evaluation.question)
    results = []
    for cell in plan["cells"]:
        frame = pd.DataFrame(cell["fit_rows"])
        matrix = features(frame.question)
        model = fit_classifier(matrix, frame.target.to_numpy(), seed=seed)
        state = fitted_state(model)
        prediction = model.predict(eval_matrix).tolist()
        positive_index = model.classes_.tolist().index(LABELS[1])
        probabilities = model.predict_proba(eval_matrix)[:, positive_index].tolist()
        # Evaluation targets are read only for scoring, never fitting or selection.
        targets = evaluation.target.tolist()
        correct = sum(a == b for a, b in zip(prediction, targets, strict=True))
        auc = (float(roc_auc_score(np.array(targets) == LABELS[1], probabilities))
               if len(set(targets)) == 2 else None)
        results.append({"n_train": cell["n_train"], "noise_rate": cell["noise_rate"],
            "n_changed_labels": cell["n_changed_labels"], "n_eval": len(targets),
            "n_correct": correct, "accuracy": float(accuracy_score(targets, prediction)),
            "macro_f1": float(f1_score(targets, prediction, labels=list(LABELS),
                                        average="macro", zero_division=0)),
            "roc_auc": auc, "fit_calls": 1, "fitted_state": state,
            "fitted_state_sha256": digest(state), "predictions": prediction,
            "probabilities_positive": probabilities,
            "fit_features_sha256": digest(matrix.tolist()),
            "fit_targets_sha256": digest(frame.target.tolist())})
    if digest(plan) != plan_hash:
        raise AssertionError("Locked plan was mutated")
    fixture = {"train": train.to_dict("records"), "eval": evaluation.to_dict("records")}
    return {"task_id": "AP205", "schema_version": 1, "synthetic_only": True,
            "seed": seed, "fixture": fixture, "fixture_sha256": digest(fixture),
            "plan": plan, "plan_sha256": plan_hash, "results": results,
            "total_fit_calls": len(results), "usage": None, "cost_usd": None,
            "warning": "Synthetic robustness only; no held-out learning curve or label-budget/router recommendation."}


def run_example(output_dir=None, *, seed=SEED):
    report = run_fixture(*make_fixture(seed), seed=seed)
    payload = canonical_json(report) + "\n"
    if output_dir is not None:
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "noise_control.json").write_text(payload, encoding="utf-8")
        scalar_keys = ("n_train", "noise_rate", "n_changed_labels", "n_eval", "n_correct",
                       "accuracy", "macro_f1", "roc_auc", "fit_calls")
        pd.DataFrame([{key: row[key] for key in scalar_keys} for row in report["results"]
                      ]).to_csv(directory / "metrics.csv", index=False, na_rep="unknown")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    print(canonical_json(run_example(args.output_dir, seed=args.seed)))


if __name__ == "__main__":
    main()
