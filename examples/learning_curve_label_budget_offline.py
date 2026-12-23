"""AP505: distinguish sampled groups from row-label exposure, entirely offline.

The existing ablation API owns subset selection. This module only records the
actual fit inputs and evaluates a real, fixed-seed synthetic classifier.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from eval.ablation import run_train_size_ablation

SEED = 42
FRACTIONS = (0.1, 0.25, 0.5, 1.0)


def content_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False).encode()).hexdigest()


def build_fixture():
    """Twelve unequal groups; every group has three classes to permit real fits."""
    frames = []
    for split, sizes in (("train", range(1, 13)), ("evaluation", (4, 5, 6))):
        records = []
        # Held-out numeric variation has its own deterministic stream, rather
        # than replaying the train (group, row) formula under a different prefix.
        evaluation_rng = np.random.default_rng(505042) if split == "evaluation" else None
        for group, size in enumerate(sizes, start=100 if split == "evaluation" else 0):
            for row in range(3 * size):
                label = str(row % 3)
                # Preserve overlapping class support, but never reuse train
                # observations as eval observations (including after parsing).
                variation = (np.sin(row * 1.7 + group) if evaluation_rng is None
                             else evaluation_rng.uniform(-1.0, 1.0))
                x = (int(label) - 1) * 0.8 + variation
                records.append({"id": f"{split}-{group:02d}-{row:03d}",
                                "group_id": f"{split}-g{group:02d}",
                                "question": f"{split} item {group}:{row} x={x:.12f}",
                                "label": label, "review_status": "not_reviewed"})
        frames.append(pd.DataFrame(records))
    return tuple(frames)


def features(questions):
    return np.array([[float(q.rsplit("x=", 1)[1])] for q in questions])


class BudgetRouter:
    def __init__(self, captures):
        self.captures = captures
        self.model = make_pipeline(StandardScaler(), LogisticRegression(
            random_state=SEED, solver="lbfgs", C=1.0, max_iter=1000))

    def fit(self, rows):
        self.model.fit(features(rows.question), rows.label)
        self.capture = {
            "ids": rows.id.tolist(),
            "group_ids": sorted(rows.group_id.unique().tolist()),
            "members": rows[["id", "group_id"]].to_dict("records"),
            "fit_input_sha256": content_hash(rows.to_dict("records")),
            "classes": self.model.classes_.tolist(),
            "coefficients": self.model[-1].coef_.tolist(),
        }
        self.captures.append(self.capture)
        return self


def run_example(output_dir=None):
    train, evaluation = build_fixture()
    captures = []

    def evaluate(router, rows):
        predictions = router.model.predict(features(rows.question)).tolist()
        router.capture.update(evaluation_ids=rows.id.tolist(), predictions=predictions)
        return {"accuracy": float(accuracy_score(rows.label, predictions))}

    table = run_train_size_ablation(
        train, evaluation, lambda: BudgetRouter(captures), fractions=FRACTIONS,
        seed=SEED, evaluator=evaluate)
    table["actual_group_fraction"] = table.n_train_groups / train.group_id.nunique()
    table["actual_row_fraction"] = table.n_train_rows / len(train)
    # Fixture assumption: each row requires one distinct label; not a pricing model.
    table["row_label_budget"] = table.n_train_rows
    for capture, record in zip(captures, table.to_dict("records")):
        capture.update(record)
    fixture = {"train": train.to_dict("records"),
               "evaluation": evaluation.to_dict("records")}
    report = {
        "seed": SEED, "review_status": "not_reviewed",
        "fixture_sha256": content_hash(fixture), "fixture": fixture,
        "n_available_train_groups": int(train.group_id.nunique()),
        "n_available_train_rows": len(train), "n_evaluation_rows": len(evaluation),
        "evaluation_sha256": content_hash(fixture["evaluation"]),
        "results": table.to_dict("records"), "manifests": captures,
        "budget_assumption": "One distinct row label per fitted row; group annotation cost unknown. "
                             "Existing label inventory is 234 rows; no new labels collected. "
                             "Nested fit exposures must not be summed as distinct labels.",
        "interpretation": "API fraction selects a seeded prefix of ceil(fraction * n_groups) "
                          "whole groups, not a row fraction. Synthetic diagnostic only: "
                          "does not establish sufficient labels for the project.",
    }
    if output_dir is not None:
        output = Path(output_dir)
        output.mkdir(parents=True, exist_ok=True)
        (output / "replay.json").write_text(json.dumps(report, indent=2, ensure_ascii=False,
                                                    allow_nan=False) + "\n")
        table.to_csv(output / "budgets.csv", index=False)
        fig = plot_budgets(report)
        fig.savefig(output / "label_budget.png", dpi=130, bbox_inches="tight")
        plt.close(fig)
    return report


def plot_budgets(report):
    table = pd.DataFrame(report["results"])
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    for ax, column, label in zip(axes, ("n_train_groups", "n_train_rows"), (
            "Fitted groups (count; available = 12)",
            "Fitted row labels (count; available = 234)")):
        ax.plot(table[column], table.accuracy, "o-", label="Same 4 fits; fixed eval n=45")
        for x, y, fraction in zip(table[column], table.accuracy, table.fraction):
            ax.annotate(f"{fraction:.0%} groups requested", (x, y),
                        xytext=(0, 8), textcoords="offset points", fontsize=7,
                        ha="right" if fraction == 1 else "left")
        ax.set(xlabel=label, ylabel="Evaluation accuracy (correct / 45 rows)",
               xlim=(0, table[column].max() * 1.15), ylim=(0, 1.08))
        ax.grid(alpha=0.25)
        ax.legend(loc="lower right", fontsize=8)
    fig.suptitle("Synthetic label-budget diagnostic — not project label sufficiency")
    fig.tight_layout()
    return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    result = run_example(args.output_dir)
    print(pd.DataFrame(result["results"]).to_string(index=False))
    print("fixture_sha256:", result["fixture_sha256"])


if __name__ == "__main__":
    main()
