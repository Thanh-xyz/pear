"""AP210: fixed synthetic feature ablation, two estimands, no live inference."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import unicodedata

import pandas as pd
from sklearn.tree import DecisionTreeClassifier


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def normalized(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def build_fixture():
    """Locked before evaluation: train x=z; large eval group agrees only with x.

    Targets are toy binary outcomes, NOT project routing labels. No random search,
    tuning, threshold selection, or real dataset is involved.
    """
    train = []
    for i, x in enumerate(range(-6, 7)):
        if x == 0:
            continue
        train.append({"id": f"train-{i}", "group_id": f"train-g{len(train)//2}",
                      "question": f"Toy coordinates x={x} z={x}",
                      "x": x, "z": x, "target": int(x > 0)})
    evaluation = []
    for group, size in (("large", 8), ("small-a", 2), ("small-b", 2)):
        for j in range(size):
            magnitude = 10 + len(evaluation)
            x = magnitude if j % 2 else -magnitude
            z = -x
            target = int((x if group == "large" else z) > 0)
            evaluation.append({"id": f"eval-{len(evaluation)}", "group_id": group,
                               "question": f"Toy coordinates x={x} z={z}",
                               "x": x, "z": z, "target": target})
    return pd.DataFrame(train), pd.DataFrame(evaluation)


def validate_scope(train, evaluation):
    for column in ("id", "group_id", "question"):
        left, right = train[column], evaluation[column]
        if column == "question":
            left, right = left.map(normalized), right.map(normalized)
        if set(left) & set(right):
            raise ValueError(f"Train/eval overlap: {column}")
    for frame in (train, evaluation):
        if frame.id.duplicated().any() or frame.question.map(normalized).duplicated().any():
            raise ValueError("Duplicate fixture ID/content")


def fit_predict(train, evaluation):
    """Fit exactly two feature variants, each only on train, predict eval once."""
    validate_scope(train, evaluation)
    predictions = evaluation[["id", "group_id", "target"]].copy()
    fits = []
    for variant, feature in (("x_only", "x"), ("z_only", "z")):
        model = DecisionTreeClassifier(max_depth=1, random_state=210)
        model.fit(train[[feature]], train.target)
        predictions[variant] = model.predict(evaluation[[feature]])
        fits.append({"variant": variant, "features": [feature],
                     "classifier": "DecisionTreeClassifier(max_depth=1, random_state=210)",
                     "train_ids": train.id.tolist(), "n_train_rows": len(train),
                     "fit_input_sha256": digest(train[[feature, "target"]].to_dict("records")),
                     "tree_thresholds": model.tree_.threshold.tolist(),
                     "tree_node_samples": model.tree_.n_node_samples.tolist()})
    return predictions, fits


VARIANTS = ("x_only", "z_only")


def summarize(predictions):
    """Both estimands consume this SAME wide prediction table, no re-fit."""
    if predictions.empty or predictions.id.isna().any() or predictions.id.duplicated().any():
        raise ValueError("Nonempty unique prediction IDs required")
    if predictions[["group_id", "target", *VARIANTS]].isna().any().any():
        raise ValueError("Missing group, target, or prediction")
    sizes = predictions.groupby("group_id", sort=True).size()
    correctness = pd.DataFrame({v: predictions[v].eq(predictions.target) for v in VARIANTS})
    groups = correctness.groupby(predictions.group_id, sort=True).mean()
    metrics = [{"variant": v, "n_rows": len(predictions), "n_groups": len(sizes),
                "row_weighted_accuracy": float(correctness[v].mean()),
                "equal_group_accuracy": float(groups[v].mean())} for v in VARIANTS]
    # ID-paired contrast, z_only minus x_only; not marginal disjoint populations.
    paired = correctness.z_only.astype(int) - correctness.x_only.astype(int)
    deltas = [{"contrast": "z_only - x_only", "n_rows": len(predictions),
               "n_groups": len(sizes),
               "row_weighted_accuracy_delta": float(paired.mean()),
               "equal_group_accuracy_delta": float(paired.groupby(predictions.group_id).mean().mean())}]
    return {"n_rows": len(predictions), "n_groups": len(sizes),
            "group_sizes": {str(k): int(v) for k, v in sizes.items()},
            "per_group_accuracy": groups.reset_index().to_dict("records"),
            "metrics": metrics, "paired_deltas": deltas}


def duplicate_observation(predictions):
    """Eight new IDs for one small-a observation; copy target/predictions exactly.

    This is a reporting-weight perturbation, not new independent information.
    Group macro is invariant HERE because small-a has homogeneous correctness.
    """
    copies = pd.concat([predictions.loc[predictions.group_id.eq("small-a")].iloc[[0]]]*8,
                       ignore_index=True)
    copies["id"] = [f"synthetic-copy-{i}" for i in range(8)]
    result = pd.concat([predictions, copies], ignore_index=True)
    if result.id.duplicated().any():
        raise ValueError("Duplicate copy IDs")
    return result


def run_example(output_dir=None):
    train, evaluation = build_fixture()
    predictions, fits = fit_predict(train, evaluation)
    duplicated = duplicate_observation(predictions)
    report = {"task_id": "AP210", "synthetic_only": True,
              "fixture_sha256": digest({"train": train.to_dict("records"),
                                         "eval": evaluation.to_dict("records")}),
              "fits": fits, "original": summarize(predictions),
              "duplicated": summarize(duplicated), "api_usage": None, "cost_usd": None,
              "warning": "Offline method check only; not held-out quality or label-budget evidence"}
    if output_dir is not None:
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)
        train.to_csv(directory / "train.csv", index=False)
        evaluation.to_csv(directory / "eval.csv", index=False)
        predictions.to_csv(directory / "predictions.csv", index=False)
        duplicated.to_csv(directory / "duplicated_predictions.csv", index=False)
        for name in ("original", "duplicated"):
            for table in ("metrics", "paired_deltas", "per_group_accuracy"):
                pd.DataFrame(report[name][table]).to_csv(directory / f"{name}_{table}.csv", index=False)
        (directory / "report.json").write_text(canonical(report) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    print(canonical(run_example(args.output_dir)))


if __name__ == "__main__":
    main()
