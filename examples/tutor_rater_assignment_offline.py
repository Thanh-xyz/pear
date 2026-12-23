"""AP529: deterministic assignment-confounding witness; no real Tutor ratings.

Only observed same-question/same-reviewer differences are identified. No fitted
rater effects, imputation, causal inference, or correction of production scores.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from eval.chain_eval import RUBRIC_CRITERIA, _validate_rubric_score
from eval.tutor_review_packet import (
    _hash, build_tutor_review_packet, validate_tutor_review_packet,
)

SEED = 529  # deterministic enumeration; no stochastic draws
CONFIGS = ("synthetic-A", "synthetic-B")
RATERS = ("synthetic-lenient", "synthetic-strict")
MODE = "full"
IDENTITY = ["id", "mode", "reviewer", "config"]


def build_fixture():
    """Same four questions, two configurations, fixed mode and original rubric.

    B exceeds A by one point within EVERY question/rater cell. Assignment alone
    selects mostly lenient ratings for A and mostly strict ratings for B.
    All four dimensions repeat the same synthetic score (not independent data).
    """
    packet = build_tutor_review_packet([
        {"id": f"{i:03d}", "config": config, "mode": MODE,
         "question": f"Synthetic placeholder {i}; not a real Tutor question.",
         "response": f"Synthetic {config} response {i}; not model output."}
        for i in range(1, 5) for config in CONFIGS
    ], rubric_version="week05-v1")
    crossed = []
    for item in packet["items"]:
        p = item["payload"]
        for reviewer in RATERS:
            score = (4 if reviewer == RATERS[0] else 1) + (p["config"] == CONFIGS[1])
            crossed.append({**{k: p[k] for k in ("id", "mode", "config")},
                            "payload_hash": item["payload_hash"], "reviewer": reviewer,
                            "reviewer_kind": "fixture", "review_status": "not_reviewed",
                            "scores": dict.fromkeys(RUBRIC_CRITERIA, score)})
    biased = [r for r in crossed if r["reviewer"] == (
        RATERS[0] if ((r["config"] == CONFIGS[0]) == (r["id"] != "004")) else RATERS[1])]
    no_overlap = [r for r in crossed if r["reviewer"] == (
        RATERS[0] if r["config"] == CONFIGS[0] else RATERS[1])]
    return packet, {"unbalanced": biased, "crossed": crossed, "no_overlap": no_overlap}


def validated_frame(packet, ratings, *, criterion="correctness"):
    """Shared packet and score validators; fixture envelope stays not_reviewed.

    Do not use the real returned-rating importer: it requires a reviewed flag.
    Here missing assignments are permitted, but duplicate identities are not.
    """
    validate_tutor_review_packet(packet)
    if criterion not in RUBRIC_CRITERIA:
        raise ValueError("Unknown rubric criterion")
    expected = {(i["payload"]["id"], i["payload"]["mode"], i["payload"]["config"]): i
                for i in packet["items"]}
    payloads = [i["payload"] for i in packet["items"]]
    if not payloads or {p["config"] for p in payloads} != set(CONFIGS):
        raise ValueError("Exactly the two fixture configurations required")
    if {p["mode"] for p in payloads} != {MODE} or len({p["rubric_version"] for p in payloads}) != 1:
        raise ValueError("Fixed mode and rubric version required")
    item_sets = [{p["id"] for p in payloads if p["config"] == c} for c in CONFIGS]
    if item_sets[0] != item_sets[1]:
        raise ValueError("Configurations must share the same question set")
    for identity in item_sets[0]:
        questions = {p["question"] for p in payloads if p["id"] == identity}
        if len(questions) != 1:
            raise ValueError("Same id must bind the same question")
    rows, seen = [], set()
    fields = {"id", "mode", "config", "payload_hash", "reviewer", "reviewer_kind",
              "review_status", "scores"}
    for r in ratings:
        if not isinstance(r, dict) or set(r) != fields:
            raise ValueError("Invalid fixture rating schema")
        for k in ("id", "mode", "config", "reviewer", "payload_hash"):
            if not isinstance(r[k], str) or not r[k].strip():
                raise ValueError(f"Nonempty string required: {k}")
        if r["reviewer"] not in RATERS:
            raise ValueError("Unknown fixture reviewer")
        key = tuple(r[k] for k in IDENTITY)
        if key in seen:
            raise ValueError("Duplicate rating identity")
        seen.add(key)
        item = expected.get((r["id"], r["mode"], r["config"]))
        if item is None or r["payload_hash"] != item["payload_hash"]:
            raise ValueError("Unknown identity or payload hash mismatch")
        if r["reviewer_kind"] != "fixture" or r["review_status"] != "not_reviewed":
            raise ValueError("Synthetic fixture must remain not_reviewed")
        if not isinstance(r["scores"], dict) or set(r["scores"]) != set(RUBRIC_CRITERIA):
            raise ValueError("Complete rubric required")
        for name, value in r["scores"].items():
            _validate_rubric_score(value, name)
        rows.append({**{k: r[k] for k in IDENTITY}, "score": r["scores"][criterion]})
    return pd.DataFrame(rows, columns=IDENTITY + ["score"]).sort_values(IDENTITY).reset_index(drop=True)


def analyze_panel(packet, ratings, *, criterion="correctness"):
    """Equal-weight mean of observed B-A pairs; denominator is item/rater pairs.

    Raw means use rating counts, NOT question counts. Observed-pair deltas do not
    identify unobserved cells or a population configuration effect. Even shared
    raters are insufficient if the two configurations have no common item/rater.
    """
    frame = validated_frame(packet, ratings, criterion=criterion)
    coverage, raw = [], []
    for config in CONFIGS:
        sub = frame.loc[frame.config.eq(config)]
        raw.append({"config": config, "n_items": int(sub.id.nunique()),
                    "n_ratings": len(sub), "mean_score": float(sub.score.mean()) if len(sub) else None})
        for reviewer in RATERS:
            cell = sub.loc[sub.reviewer.eq(reviewer)]
            coverage.append({"config": config, "reviewer": reviewer,
                             "n_items": int(cell.id.nunique()), "n_ratings": len(cell),
                             "mean_score": float(cell.score.mean()) if len(cell) else None})
    a = frame.loc[frame.config.eq(CONFIGS[0])].drop(columns="config")
    b = frame.loc[frame.config.eq(CONFIGS[1])].drop(columns="config")
    pairs = a.merge(b, on=["id", "mode", "reviewer"], suffixes=("_A", "_B"),
                    how="inner", validate="one_to_one").sort_values(["id", "reviewer"])
    pairs["delta_B_minus_A"] = pairs.score_B - pairs.score_A
    means = [r["mean_score"] for r in raw]
    return {"criterion": criterion, "mode": MODE, "n_items": int(frame.id.nunique()),
            "n_ratings": len(frame), "n_pairs": len(pairs),
            "n_paired_items": int(pairs.id.nunique()),
            "n_paired_raters": int(pairs.reviewer.nunique()),
            "status": "observed_pairs_only" if len(pairs) else "not_identifiable_no_pairs",
            "raw_delta_B_minus_A": means[1] - means[0] if all(m is not None for m in means) else None,
            "paired_delta_B_minus_A": float(pairs.delta_B_minus_A.mean()) if len(pairs) else None,
            "raw": raw, "coverage": coverage, "pairs": pairs.to_dict("records")}


def run_example():
    packet, panels = build_fixture()
    result = {"synthetic_only": True, "seed": SEED, "review_status": "not_reviewed",
              "reviewer_kind": "fixture", "live_calls": 0, "human_reviews": 0,
              "human_judge_agreement": None, "usage": None, "cost": None,
              "packet_hash": packet["packet_hash"], "fixture_hash": _hash(panels),
              "panels": {name: analyze_panel(packet, rows) for name, rows in panels.items()}}
    result["result_hash"] = _hash(result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    result = run_example()
    if args.output_dir is not None:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        packet, panels = build_fixture()
        for name, value in (("result", result), ("fixture", {"packet": packet, "panels": panels})):
            with (args.output_dir / f"{name}.json").open("x", encoding="utf-8") as stream:
                json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
                stream.write("\n")
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, sort_keys=True))
