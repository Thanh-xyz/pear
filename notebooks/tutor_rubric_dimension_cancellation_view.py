"""AP494: deterministic synthetic dimension cancellation; no real review import.

Shared agreement validation/statistics come from eval.chain_eval. The equal-weight
mean is only an arithmetic witness, not a proposed Tutor quality metric.
"""
import hashlib
import json

import pandas as pd

from eval.chain_eval import RUBRIC_CRITERIA, compute_judge_agreement, pearson_corr, spearman_corr

CRITERIA = tuple(RUBRIC_CRITERIA)
LABELS = dict(zip(CRITERIA, ("Đúng", "Rõ ràng", "Sư phạm", "Tiếng Việt tự nhiên")))
SCHEDULES = {"aligned": (0, 0), "cancel_forward": (1, -1), "cancel_reverse": (-1, 1)}


def build_fixture():
    """All six literal IDs, content, source and mode are identical across arms."""
    rows = []
    for i, base in enumerate((2, 2, 3, 3, 4, 4), 1):
        rows.append({"id": f"synthetic-{i:03d}", "mode": "full",
                     "source": "AP494-synthetic-only", "config": "fixture-only",
                     "question": f"Synthetic placeholder {i}; not a Tutor evaluation.",
                     "response": f"Fixed synthetic response {i}.",
                     "review_status": "not_reviewed",
                     "scores": dict(zip(CRITERIA, (base, 4, base, 3)))})
    return rows


def analyze_fixture(reference):
    """Use existing strict (id, mode) pairing and integer score validation."""
    if not reference:
        raise ValueError("Nonempty synthetic fixture required")
    if len({(r["source"], r["mode"], r["config"]) for r in reference}) != 1:
        raise ValueError("Source, mode and config must stay fixed")
    cells, metrics, means, agreements = [], [], [], {}
    left = [{"id": r["id"], "mode": r["mode"], **r["scores"]} for r in reference]
    for schedule, (dc, dp) in SCHEDULES.items():
        right = []
        for row in reference:
            scores = dict(row["scores"])
            scores[CRITERIA[0]] += dc
            scores[CRITERIA[2]] += dp
            right.append({"id": row["id"], "mode": row["mode"], **scores})
        agreement = compute_judge_agreement(left, right)
        agreements[schedule] = agreement
        lookup = {(r["id"], r["mode"]): r for r in right}
        for row in reference:
            other = lookup[row["id"], row["mode"]]
            payload = {k: row[k] for k in ("id", "mode", "source", "config", "question", "response")}
            payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
            differences = []
            for criterion in CRITERIA:
                a, b = row["scores"][criterion], other[criterion]
                differences.append(b - a)
                cells.append({"schedule": schedule, "id": row["id"], "mode": row["mode"],
                              "source": row["source"], "payload_hash": payload_hash,
                              "review_status": "not_reviewed", "criterion": criterion,
                              "criterion_vi": LABELS[criterion], "side_a": a, "side_b": b,
                              "signed_difference": b - a})
            a_sum = sum(row["scores"].values())
            b_sum = sum(other[c] for c in CRITERIA)
            assert a_sum == b_sum and sum(differences) == 0
            means.append({"schedule": schedule, "id": row["id"], "mode": row["mode"],
                          "source": row["source"], "payload_hash": payload_hash,
                          "sum_a": a_sum, "sum_b": b_sum, "sum_delta": sum(differences),
                          "mean_a": a_sum / 4, "mean_b": b_sum / 4})
        for criterion in CRITERIA:
            deltas = [r[criterion] - a[criterion] for a, r in zip(left, right)]
            metrics.append({"schedule": schedule, "criterion": criterion,
                            "criterion_vi": LABELS[criterion],
                            **agreement["by_criterion"][criterion],
                            "signed_difference": sum(deltas) / len(deltas)})
    cell_frame, mean_frame = pd.DataFrame(cells), pd.DataFrame(means)
    aggregate = []
    for schedule, frame in mean_frame.groupby("schedule", sort=False):
        a, b = frame.mean_a.tolist(), frame.mean_b.tolist()
        aggregate.append({"schedule": schedule, "n_pairs": len(a),
                          "mae": sum(abs(x-y) for x, y in zip(a,b))/len(a),
                          "signed_difference": sum(y-x for x,y in zip(a,b))/len(a),
                          "exact_agreement": sum(x == y for x,y in zip(a,b))/len(a),
                          "pearson": pearson_corr(a,b), "spearman": spearman_corr(a,b)})
    commitment = {"fixture": reference, "schedules": SCHEDULES, "criteria": CRITERIA}
    fixture_hash = hashlib.sha256(json.dumps(commitment, sort_keys=True, ensure_ascii=False,
                                            allow_nan=False).encode()).hexdigest()
    return {"cells": cell_frame, "metrics": pd.DataFrame(metrics, dtype=object),
            "means": mean_frame, "aggregate": pd.DataFrame(aggregate),
            "agreements": agreements, "fixture_sha256": fixture_hash,
            "provenance": {"synthetic_only": True, "seed": None, "deterministic": True,
                           "review_status": "not_reviewed", "human_reviews": 0,
                           "live_calls": 0, "usage": None, "cost": None}}


def run_experiment():
    return analyze_fixture(build_fixture())


def plot_differences(result):
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8), constrained_layout=True)
    for schedule, frame in result["metrics"].groupby("schedule", sort=False):
        x = list(range(4))
        axes[0].plot(x, frame.signed_difference.astype(float), "o-", label=schedule)
        axes[1].plot(x, frame.mae.astype(float), "o-", label=schedule)
    for ax in axes:
        ax.set_xticks(range(4), [LABELS[c] for c in CRITERIA], rotation=15)
        ax.set_xlabel("Rubric criterion (integer ratings 1–5)")
        ax.grid(alpha=.25)
        ax.legend(fontsize=8)
    axes[0].axhline(0, color="gray", linewidth=.7)
    axes[0].set(ylabel="Mean signed difference B − A (points)", ylim=(-1.3, 1.3))
    axes[1].set(ylabel="Mean absolute error (points)", ylim=(0, 1.3))
    fig.suptitle("Synthetic only: n=6/6 paired IDs per criterion per schedule; one source, full mode")
    return fig
