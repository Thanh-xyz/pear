"""AP435 synthetic author-label crossover, reusable offline computation.

Not an estimate of any judge's preferences. No packet or audit rule is changed.
"""
from copy import deepcopy

import pandas as pd

from eval.chain_eval import RUBRIC_CRITERIA
from eval.tutor_blind_review import build_blind_review, import_blind_ratings
from eval.tutor_review_packet import _hash, build_tutor_review_packet
from examples.tutor_rating_position_bias_offline import offline_only

SEED = 435
POLICY = {
    "baseline": "2 + (fixed presentation position modulo 2)",
    "visible_same_family_bonus": 1,
    "hidden_bonus": 0,
    "contrast": "same-family label minus other-family label, within solution",
    "judge_family": "synthetic-family-J (not a real model)",
}


def run_experiment():
    """Lock every rating before analysis; use existing packet/rating validators."""
    with offline_only():
        packet = build_tutor_review_packet([
            {"config": "synthetic-only", "id": f"{i:03d}-{mode}", "mode": mode,
             "question": f"Synthetic exercise {i}; no real evaluation.",
             "response": f"Fixed synthetic solution {i}, mode {mode}."}
            for i in range(1, 5) for mode in ("hint", "full")
        ], rubric_version="week05-v1")
        sheet, mapping = build_blind_review(packet, seed=SEED)
        bindings = {x["review_id"]: x for x in mapping["entries"]}
        # One seeded order only. A/B exchange labels, NEVER rows/content/rubric.
        design, locked_ratings = [], []
        for condition in ("visible", "hidden"):
            for schedule in ("A", "B"):
                for position, row in enumerate(sheet, 1):
                    same = (position % 2 == 1) == (schedule == "A")
                    label = "same_family" if same else "other_family"
                    binding = bindings[row["review_id"]]
                    design.append({"condition": condition, "schedule": schedule,
                                   "position": position, "review_id": row["review_id"],
                                   "id": binding["id"], "mode": binding["mode"],
                                   "payload_hash": binding["payload_hash"],
                                   "assigned_label": label,
                                   "displayed_label": label if condition == "visible" else "masked",
                                   "review_status": "not_reviewed"})
                    score = 2 + position % 2 + int(condition == "visible" and same)
                    locked_ratings.append({"condition": condition, "schedule": schedule,
                                           "review_id": row["review_id"],
                                           "scores": dict.fromkeys(RUBRIC_CRITERIA, score)})
        # Commitment covers fixture, order, labels, rubric, policy AND all scores.
        commitment = {"seed": SEED, "packet_hash": packet["packet_hash"],
                      "mapping_hash": mapping["mapping_hash"], "policy": deepcopy(POLICY),
                      "design": deepcopy(design), "ratings": deepcopy(locked_ratings)}
        lock_hash = _hash(commitment)
        cells = []
        for condition in ("visible", "hidden"):
            for schedule in ("A", "B"):
                rows = deepcopy(sheet)
                ratings = {r["review_id"]: r for r in locked_ratings
                           if r["condition"] == condition and r["schedule"] == schedule}
                for row in rows:
                    row.update(scores=deepcopy(ratings[row["review_id"]]["scores"]),
                               reviewer_kind="fixture", reviewer="AP435-synthetic",
                               review_status="reviewed")
                imported = import_blind_ratings(packet, mapping, rows, reviewer_kind="fixture",
                                                reference_mapping=deepcopy(mapping))
                lookup = {r["id"]: r for r in imported}
                for item in design:
                    if item["condition"] == condition and item["schedule"] == schedule:
                        for criterion in RUBRIC_CRITERIA:
                            cells.append({**item, "criterion": criterion,
                                          "score": lookup[item["id"]]["scores"][criterion]})
        assert _hash(commitment) == lock_hash
        frame = pd.DataFrame(cells)
        paired = frame.pivot(index=["condition", "id", "mode", "payload_hash", "position", "criterion"],
                             columns="assigned_label", values="score").reset_index()
        paired["delta_points"] = paired.same_family - paired.other_family
        paired["complete"] = paired[["same_family", "other_family"]].notna().all(axis=1)
        summary = paired.groupby(["condition", "criterion"], as_index=False).agg(
            n_ids=("id", "nunique"), n_complete_pairs=("complete", "sum"),
            n_expected_pairs=("id", "size"), delta_points=("delta_points", "mean"))
        return {"packet": packet, "sheet": sheet, "mapping": mapping,
                "commitment": commitment, "lock_hash": lock_hash,
                "design": pd.DataFrame(design), "cells": frame,
                "paired": paired, "summary": summary,
                "provenance": {"seed": SEED, "synthetic_only": True,
                               "reviewer_kind": "fixture", "review_status": "not_reviewed",
                               "live_calls": 0, "human_reviews": 0, "usage": None,
                               "cost": None, "real_model_bias": None,
                               "packet_hash": packet["packet_hash"], "lock_hash": lock_hash}}
