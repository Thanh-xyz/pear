"""AP313: synthetic complete-case sensitivity, separate from packet evaluation."""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
import json
from unittest.mock import patch

import pandas as pd

from eval.chain_eval import RUBRIC_CRITERIA, pearson_corr, spearman_corr
from eval.tutor_review_packet import (
    _hash, agreement_records, build_tutor_review_packet,
    validate_tutor_review_packet,
)

CONFIG = "AP313-synthetic"
KEYS = ("config", "id", "mode", "payload_hash")
POLICY = {"reference": [1, 2, 1, 5], "judge": [1, 2, 5, 1],
          "drop_high_disagreement": ["003", "004"],
          "drop_low_disagreement": ["001", "002"],
          "unit": "judge identity x criterion; reference never masked"}


@contextmanager
def offline_only():
    def denied(*args, **kwargs):
        raise RuntimeError("AP313 network disabled")
    with patch("socket.socket", denied), patch("socket.create_connection", denied), \
            patch("socket.getaddrinfo", denied):
        yield


def build_fixture() -> dict:
    packet = build_tutor_review_packet([
        {"config": CONFIG, "id": f"{i:03}", "mode": mode,
         "question": f"Synthetic question {i}; not real review.",
         "response": f"Synthetic {mode} response {i}; fixture only."}
        for mode in ("hint", "full") for i in range(1, 5)
    ], rubric_version="week05-v1")
    ratings = {}
    for side in ("reference", "judge"):
        rows = []
        for item in packet["items"]:
            p = item["payload"]
            score = POLICY[side][int(p["id"]) - 1]
            rows.append({**{k: p[k] for k in KEYS[:-1]},
                         "payload_hash": item["payload_hash"],
                         "reviewer_kind": "fixture", "review_status": "reviewed",
                         "reviewer": f"AP313-synthetic-{side}-not-human",
                         "scores": dict.fromkeys(RUBRIC_CRITERIA, score)})
        agreement_records(packet, rows, config=CONFIG, reviewer_kind="fixture")
        ratings[side] = rows
    # Lock the entire complete schedule before constructing either missingness arm.
    sealed = {"packet": packet, "ratings": ratings, "policy": deepcopy(POLICY)}
    return {**sealed, "fixture_hash": _hash(sealed)}


def validate_fixture(fixture: dict) -> None:
    sealed = {k: fixture[k] for k in ("packet", "ratings", "policy")}
    if _hash(sealed) != fixture["fixture_hash"]:
        raise ValueError("Locked complete fixture changed")
    validate_tutor_review_packet(fixture["packet"])
    for rows in fixture["ratings"].values():
        agreement_records(fixture["packet"], rows, config=CONFIG, reviewer_kind="fixture")


def make_masks(fixture: dict) -> dict:
    validate_fixture(fixture)
    return {arm: sorted([
        tuple(row[k] for k in KEYS) + (criterion,)
        for row in fixture["ratings"]["judge"] if row["id"] in fixture["policy"][arm]
        for criterion in RUBRIC_CRITERIA
    ]) for arm in ("drop_high_disagreement", "drop_low_disagreement")}


def apply_mask(fixture: dict, mask) -> dict:
    """Delete only specified judge cells on copies; never insert 0/None scores."""
    validate_fixture(fixture)
    available = {tuple(r[k] for k in KEYS) + (c,)
                 for r in fixture["ratings"]["judge"] for c in RUBRIC_CRITERIA}
    cells = [tuple(cell) for cell in mask]
    if len(set(cells)) != len(cells) or not set(cells) <= available:
        raise ValueError("Unknown or duplicate masked identity/hash/criterion")
    ratings = deepcopy(fixture["ratings"])
    for row in ratings["judge"]:
        for c in RUBRIC_CRITERIA:
            if tuple(row[k] for k in KEYS) + (c,) in set(cells):
                del row["scores"][c]
    return ratings


def descriptive_analysis(fixture: dict, ratings: dict) -> dict:
    """Cellwise complete cases, NOT the official complete-packet evaluator.

    Any supplied cell must equal the locked schedule; only deletion is allowed.
    Joins bind config/id/mode/payload_hash and reject duplicates or stale hashes.
    """
    validate_fixture(fixture)
    if set(ratings) != {"reference", "judge"}:
        raise ValueError("Both fixture sides required")
    indices = {}
    for side, rows in ratings.items():
        locked = {tuple(r[k] for k in KEYS): r for r in fixture["ratings"][side]}
        index = {}
        for row in rows:
            key = tuple(row[k] for k in KEYS)
            if key not in locked or key in index:
                raise ValueError("Unknown/hash-mismatched or duplicate identity")
            expected = deepcopy(locked[key])
            scores = row["scores"]
            if not set(scores) <= set(RUBRIC_CRITERIA):
                raise ValueError("Unknown criterion")
            expected["scores"] = {c: expected["scores"][c] for c in scores}
            if _hash(row) != _hash(expected):
                raise ValueError("Observed rating differs from locked fixture")
            index[key] = scores
        indices[side] = index
    cells = []
    for item in fixture["packet"]["items"]:
        p = item["payload"]
        key = tuple(p[k] for k in KEYS[:-1]) + (item["payload_hash"],)
        for c in RUBRIC_CRITERIA:
            a = indices["reference"].get(key, {}).get(c)
            b = indices["judge"].get(key, {}).get(c)
            cells.append({**dict(zip(KEYS, key)), "criterion": c,
                          "reference": a, "judge": b,
                          "paired": a is not None and b is not None})
    frame = pd.DataFrame(cells)
    table = []
    for mode in ("all", "hint", "full"):
        for criterion in ("all", *RUBRIC_CRITERIA):
            group = frame
            if mode != "all":
                group = group[group["mode"] == mode]
            if criterion != "all":
                group = group[group["criterion"] == criterion]
            observed = group[group["paired"]]
            a, b = observed["reference"].tolist(), observed["judge"].tolist()
            n = len(a)
            table.append({"mode": mode, "criterion": criterion,
                          "n_expected_pairs": len(group), "n_pairs": n,
                          "n_reference_observed": int(group.reference.notna().sum()),
                          "n_judge_observed": int(group.judge.notna().sum()),
                          "coverage": n / len(group),
                          "exact_agreement": sum(x == y for x, y in zip(a, b)) / n if n else None,
                          "mae": sum(abs(x - y) for x, y in zip(a, b)) / n if n else None,
                          "pearson": pearson_corr(a, b), "spearman": spearman_corr(a, b)})
    return {"label": "synthetic descriptive cellwise complete-case only",
            "cells": cells, "table": table}


def run_example() -> dict:
    with offline_only():
        fixture = build_fixture()
        masks = make_masks(fixture)
        result = {"synthetic_only": True, "fixture": fixture,
                  "full_agreement": descriptive_analysis(fixture, fixture["ratings"]),
                  "arms": {arm: {"mask": mask, "n_missing_judge_cells": len(mask),
                                  "ratings": apply_mask(fixture, mask),
                                  "complete_case": descriptive_analysis(fixture, apply_mask(fixture, mask))}
                           for arm, mask in masks.items()},
                  "human_reviews": 0, "live_calls": 0, "usage": None, "cost": None,
                  "official_packet_agreement": None,
                  "limit": "Outcome-dependent synthetic masks, not an estimate of real missingness or Tutor quality. Cells are not independent reviews."}
        result["result_hash"] = _hash(result)
        return result


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
