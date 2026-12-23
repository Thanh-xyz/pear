"""AP461: locked synthetic mode-confounding witness; no inference or human ratings."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json

import pandas as pd

from eval.chain_eval import RUBRIC_CRITERIA, compute_judge_agreement
from eval.tutor_review_packet import build_tutor_review_packet, agreement_records

CONFIG = "AP461-synthetic-only"
SEED = 461  # permutation control only; fixture never sampled/optimized
KEYS = ["config", "id", "mode", "payload_hash"]
# Fixed before analysis. Same four IDs in each mode, identical rubric axes.
SCORES = {"hint": ((1, 1, 2, 2), (2, 2, 1, 1)),
          "full": ((4, 4, 5, 5), (5, 5, 4, 4))}


def build_fixture():
    packet = build_tutor_review_packet([
        {"config": CONFIG, "id": f"synthetic-{i:03}", "mode": mode,
         "question": f"Synthetic placeholder {i}; no real question content.",
         "response": f"Synthetic {mode} placeholder; not a Tutor output."}
        for mode in SCORES for i in range(4)
    ], rubric_version="week05-v1")
    left, right = [], []
    for item in packet["items"]:
        p = item["payload"]
        i = int(p["id"].rsplit("-", 1)[1])
        for side, rows in enumerate((left, right)):
            rows.append({**{k: p[k] for k in KEYS[:-1]},
                         "payload_hash": item["payload_hash"],
                         "reviewer_kind": "fixture", "review_status": "reviewed",
                         "reviewer": f"synthetic-side-{side}-not-human",
                         "scores": dict.fromkeys(RUBRIC_CRITERIA, SCORES[p["mode"]][side][i])})
    return packet, left, right


def paired_frame(packet, left, right):
    """Validate sealed identities with the shared packet API before pandas 1:1 join.

    Fixture roles remain fixture. The human-only wrapper is deliberately NOT used;
    its underlying identity scorer accepts fixture records without false role labels.
    Complete valid pairs required: no missing-score imputation or silent attrition.
    """
    a = agreement_records(packet, left, config=CONFIG, reviewer_kind="fixture")
    b = agreement_records(packet, right, config=CONFIG, reviewer_kind="fixture")
    compute_judge_agreement(a, b)  # shared rubric range/type validation
    def flatten(rows, side):
        return pd.DataFrame([{**{k: r[k] for k in KEYS},
                              **{f"{c}_{side}": r["scores"][c] for c in RUBRIC_CRITERIA}}
                             for r in rows])
    frame = flatten(left, "reference").merge(flatten(right, "judge"), on=KEYS,
                                                validate="one_to_one")
    return frame.sort_values(KEYS).reset_index(drop=True)


def summarize_pairs(frame):
    """Pooled and mode strata of the SAME valid identities, using shared scoring.

    n_pairs means rating-cell pairs, n_identity_pairs means config/id/mode pairs.
    Overall repeats the four axes; these cells are not independent observations.
    """
    rows = []
    for mode in ("pooled", "hint", "full"):
        group = frame if mode == "pooled" else frame.loc[frame["mode"] == mode]
        sides = []
        for side in ("reference", "judge"):
            sides.append([{"id": r["id"], "mode": r["mode"],
                           **{c: r[f"{c}_{side}"] for c in RUBRIC_CRITERIA}}
                          for r in group.to_dict("records")])
        agreement = compute_judge_agreement(*sides)
        for criterion, stats in [("overall_cells", agreement["overall"]),
                                 *agreement["by_criterion"].items()]:
            criteria = RUBRIC_CRITERIA if criterion == "overall_cells" else (criterion,)
            x = [r[f"{c}_reference"] for r in group.to_dict("records") for c in criteria]
            y = [r[f"{c}_judge"] for r in group.to_dict("records") for c in criteria]
            reason = ("fewer_than_two_pairs" if len(x) < 2 else
                      "constant_reference_or_judge" if len(set(x)) < 2 or len(set(y)) < 2 else None)
            rows.append({"mode": mode, "criterion": criterion,
                         "n_identity_pairs": len(group), **stats,
                         "reference_mean": sum(x) / len(x) if x else None,
                         "judge_mean": sum(y) / len(y) if y else None,
                         "correlation_undefined_reason": reason})
    return pd.DataFrame(rows)


def run_example():
    packet, left, right = build_fixture()
    frame = paired_frame(packet, left, right)
    canonical = json.dumps({"packet": packet, "reference": left, "judge": right},
                           sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    summary = summarize_pairs(frame)
    # Independently permute right rows WITHIN each mode; retain identities and values.
    shuffled = []
    for mode in SCORES:
        subset = [r for r in right if r["mode"] == mode]
        order = pd.Series(range(len(subset))).sample(frac=1, random_state=SEED).tolist()
        shuffled.extend(deepcopy(subset[i]) for i in order)
    control = summarize_pairs(paired_frame(packet, left[::-1], shuffled))
    pd.testing.assert_frame_equal(summary, control)
    return {"synthetic_only": True, "review_status": "not_reviewed", "seed": SEED,
            "fixture_sha256": hashlib.sha256(canonical.encode()).hexdigest(),
            "packet_hash": packet["packet_hash"], "paired": frame, "summary": summary,
            "permutation_invariant": True}


def plot_witness(frame):
    import matplotlib.pyplot as plt
    criterion = RUBRIC_CRITERIA[0]
    fig, ax = plt.subplots(figsize=(7, 5))
    for mode, marker in (("hint", "o"), ("full", "s")):
        g = frame.loc[frame["mode"] == mode]
        points = g.groupby([f"{criterion}_reference", f"{criterion}_judge"]).size()
        ax.scatter(points.index.get_level_values(0), points.index.get_level_values(1),
                   s=points.to_numpy() * 100, marker=marker,
                   label=f"{mode}: n={len(g)} identity pairs (2 per point)")
    ax.plot([1, 5], [1, 5], "k--", label="Equal scores (not a fitted line)")
    ax.set(xlabel=f"Synthetic reference {criterion} (rubric points, 1–5)",
           ylabel=f"Synthetic judge {criterion} (rubric points, 1–5)",
           xlim=(.7, 5.3), ylim=(.7, 5.3), xticks=range(1, 6), yticks=range(1, 6),
           title="Synthetic mode-confounding witness; not_reviewed; n=8 pairs")
    ax.legend(fontsize=8)
    fig.tight_layout()
    return fig


if __name__ == "__main__":
    result = run_example()
    print(json.dumps({k: v for k, v in result.items() if k not in {"paired", "summary"}}, indent=2))
    print(result["summary"].to_string(index=False))
