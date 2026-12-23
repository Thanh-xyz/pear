"""AP506: synthetic repeated-configuration uncertainty, never real human/judge ratings.

The estimand is the pooled rating-pair correlation for ONE criterion and mode.
Question bootstrap changes uncertainty, not the point estimate or weighting rule.
"""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd

from eval.chain_eval import RUBRIC_CRITERIA, compute_judge_agreement, pearson_corr, spearman_corr
from eval.tutor_review_packet import agreement_records, build_tutor_review_packet

SEED = 506
MODE = "full"
CRITERION = "correctness"
KEYS = ["config", "id", "mode", "payload_hash"]
HUMAN = (1, 1, 2, 2, 3, 3, 3, 4, 4, 5, 5, 5, 2, 4, 1, 5)
JUDGE = (1, 2, 1, 3, 2, 4, 3, 3, 5, 4, 5, 3, 2, 5, 2, 4)


def build_fixture():
    """Four different response configurations per question, all in full mode.

    Ratings deliberately repeat within question to expose pseudo-replication.
    Other rubric dimensions are placeholders, not independently measured axes.
    """
    packet = build_tutor_review_packet([
        {"id": f"synthetic-{i:03}", "config": f"fixture-config-{c}", "mode": MODE,
         "question": f"Synthetic placeholder question {i}; not real evaluation data.",
         "response": f"Synthetic configuration {c}; not model output."}
        for i in range(len(HUMAN)) for c in range(4)
    ], rubric_version="week05-v1")
    sides = ([], [])
    for item in packet["items"]:
        p = item["payload"]
        i = int(p["id"].rsplit("-", 1)[1])
        for side, values in enumerate((HUMAN, JUDGE)):
            sides[side].append({**{k: p[k] for k in KEYS[:-1]},
                                "payload_hash": item["payload_hash"],
                                "reviewer_kind": "fixture", "review_status": "reviewed",
                                "reviewer": f"synthetic-{side}-not-human-or-gemini",
                                "scores": dict.fromkeys(RUBRIC_CRITERIA, values[i])})
    return packet, *sides


def paired_frame(packet, human_fixture, judge_fixture):
    """Validate via shared packet/scorer APIs, then join on the FULL identity.

    Names denote simulated roles only. Both sides retain reviewer_kind=fixture.
    Group id assumes packet IDs already identify globally unique original questions.
    """
    configs = {item["payload"]["config"] for item in packet["items"]}
    for rows in (human_fixture, judge_fixture):
        if {r["config"] for r in rows} != configs:
            raise ValueError("Unexpected or missing configuration")
    for config in sorted(configs):
        a = agreement_records(packet, [r for r in human_fixture if r["config"] == config],
                              config=config, reviewer_kind="fixture")
        b = agreement_records(packet, [r for r in judge_fixture if r["config"] == config],
                              config=config, reviewer_kind="fixture")
        compute_judge_agreement(a, b)  # shared rubric validation, no altered scorer

    def flatten(rows, side):
        return pd.DataFrame([{**{k: r[k] for k in KEYS},
                              side: r["scores"][CRITERION]} for r in rows])

    frame = flatten(human_fixture, "human_fixture").merge(
        flatten(judge_fixture, "judge_fixture"), on=KEYS, validate="one_to_one", how="outer",
        indicator=True)
    if not frame["_merge"].eq("both").all() or set(frame["mode"]) != {MODE}:
        raise ValueError("Complete matched ratings in one fixed mode required")
    return frame.drop(columns="_merge").sort_values(KEYS).reset_index(drop=True)


def resample_pairs(frame, *, unit, rng):
    """Resample already-paired records; repeated draws retain occurrence identity.

    Each question draw appends its entire configuration block, without deduplication.
    Unequal group sizes are permitted: total rows can then vary by replicate.
    """
    if frame.empty:
        raise ValueError("Nonempty paired frame required")
    if unit == "row":
        sample = frame.iloc[rng.integers(0, len(frame), len(frame))].copy()
        sample["draw"] = np.arange(len(sample))
        return sample.reset_index(drop=True)
    if unit != "question":
        raise ValueError("unit must be row or question")
    ids = sorted(frame["id"].unique())
    draws = rng.choice(ids, size=len(ids), replace=True)
    return pd.concat([frame.loc[frame["id"].eq(qid)].assign(draw=i)
                      for i, qid in enumerate(draws)], ignore_index=True)


def bootstrap_summary(frame, *, n_bootstrap=1000, seed=SEED):
    """Percentile 95% intervals conditional on defined replicates; null != zero.

    These intervals illustrate the unit of resampling; with few groups or many
    invalid replicates they must not be interpreted as calibrated coverage.
    """
    if type(n_bootstrap) is not int or n_bootstrap < 1:
        raise ValueError("n_bootstrap must be a positive integer")
    results = []
    for unit in ("row", "question"):
        rng = np.random.default_rng(seed)
        values = {"pearson": [], "spearman": []}
        funcs = {"pearson": pearson_corr, "spearman": spearman_corr}
        for _ in range(n_bootstrap):
            sample = resample_pairs(frame, unit=unit, rng=rng)
            for name, func in funcs.items():
                values[name].append(func(sample["human_fixture"], sample["judge_fixture"]))
        for name, func in funcs.items():
            valid = [v for v in values[name] if v is not None]
            lo, hi = np.quantile(valid, [0.025, 0.975]).tolist() if valid else (None, None)
            results.append({"unit": unit, "metric": name, "criterion": CRITERION,
                            "estimate": func(frame["human_fixture"], frame["judge_fixture"]),
                            "ci95_low": lo, "ci95_high": hi,
                            "ci95_width": hi - lo if valid else None,
                            "n_bootstrap": n_bootstrap, "n_valid": len(valid),
                            "n_undefined": n_bootstrap - len(valid),
                            "n_rating_pairs": len(frame),
                            "n_unique_questions": frame["id"].nunique()})
    return results


def run_demo(n_bootstrap=1000):
    packet, human, judge = build_fixture()
    frame = paired_frame(packet, human, judge)
    serialized = json.dumps({"packet": packet, "human_fixture": human, "judge_fixture": judge},
                            sort_keys=True, ensure_ascii=False, allow_nan=False)
    return {"seed": SEED, "fixture_sha256": hashlib.sha256(serialized.encode()).hexdigest(),
            "packet_hash": packet["packet_hash"], "mode": MODE, "criterion": CRITERION,
            "review_status": "not_reviewed", "provenance": "synthetic-only; no API or human review",
            "n_rating_pairs": len(frame), "n_unique_questions": frame["id"].nunique(),
            "n_configurations": frame["config"].nunique(),
            "summary": bootstrap_summary(frame, n_bootstrap=n_bootstrap)}


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2, allow_nan=False))
