"""AP211: prespecified synthetic sensitivity arms, never human review or inference."""
from __future__ import annotations

from copy import deepcopy
import json

import pandas as pd

from eval.chain_eval import RUBRIC_CRITERIA, SAME_FAMILY_BIAS_NOTE
from eval.tutor_review_packet import build_tutor_review_packet, compute_packet_agreement

CONFIG = "AP211-synthetic"
ARMS = ("identical", "level_shift", "ceiling", "partial")


def build_fixture() -> dict:
    """Deterministic packet, both modes, string IDs and existing sealed rubric."""
    return build_tutor_review_packet([
        {"config": CONFIG, "id": f"{index:03}", "mode": mode,
         "question": f"Mẫu synthetic {index}; không đánh giá chất lượng thật.",
         "response": f"Nội dung giả lập — {mode}; không phải output Tutor thật."}
        for mode in ("full", "hint") for index in range(1, 5)
    ], rubric_version="week05-v1")


def fixture_ratings(packet: dict, arm: str) -> tuple[list, list]:
    if arm not in ARMS:
        raise ValueError("Unknown prespecified arm")
    reference, judge = [], []
    for item in packet["items"]:
        payload = item["payload"]
        value = 5 if arm == "ceiling" else int(payload["id"])
        row = {**{key: payload[key] for key in ("config", "id", "mode")},
               "payload_hash": item["payload_hash"], "reviewer_kind": "fixture",
               "review_status": "reviewed", "reviewer": "synthetic-only-not-human",
               "scores": dict.fromkeys(RUBRIC_CRITERIA, value)}
        reference.append(row)
        other = deepcopy(row)
        if arm == "level_shift":
            other["scores"] = dict.fromkeys(RUBRIC_CRITERIA, value + 1)
        judge.append(other)
    if arm == "partial":
        judge = [r for r in judge if (r["id"], r["mode"]) != ("004", "hint")]
        next(r for r in judge if (r["id"], r["mode"]) == ("003", "hint"))["scores"].pop("natural_vi")
    return reference, judge


def synthetic_contract_check(packet: dict, reference: list, judge: list) -> dict:
    """Test wrapper role assertions on copies ONLY, without claiming human authorship.

    The API requires human/judge assertions and complete ratings. Original fixture
    metadata is preserved in output; partial data must fail rather than be imputed.
    """
    left, right = deepcopy(reference), deepcopy(judge)
    for kind, rows in (("human", left), ("judge", right)):
        for row in rows:
            row["reviewer_kind"] = kind
    try:
        result = compute_packet_agreement(packet, left, right, config=CONFIG)
    except ValueError as exc:
        return {"status": "unsupported_incomplete_ratings", "agreement": None,
                "reason": str(exc)}
    return {"status": "computed_synthetic_role_assertions_only", "agreement": result,
            "reason": None}


def descriptive_table(packet: dict, reference: list, judge: list) -> list[dict]:
    """Cell pairs keyed by sealed identity; no positional join or missing-as-zero."""
    keys = ("config", "id", "mode", "payload_hash")
    def index(rows):
        return {tuple(row[key] for key in keys): row["scores"] for row in rows}
    left, right = index(reference), index(judge)
    cells = []
    for item in packet["items"]:
        payload = item["payload"]
        identity = tuple(payload[k] for k in keys[:-1]) + (item["payload_hash"],)
        for criterion in RUBRIC_CRITERIA:
            a = left.get(identity, {}).get(criterion)
            b = right.get(identity, {}).get(criterion)
            paired = a is not None and b is not None
            cells.append({"mode": payload["mode"], "criterion": criterion,
                          "paired": paired, "difference": b - a if paired else None})
    frame = pd.DataFrame(cells)
    table = []
    for mode in ("all", "full", "hint"):
        for criterion in ("all", *RUBRIC_CRITERIA):
            group = frame
            if mode != "all":
                group = group[group["mode"] == mode]
            if criterion != "all":
                group = group[group["criterion"] == criterion]
            paired = group[group["paired"]]["difference"]
            count = len(paired)
            table.append({"mode": mode, "criterion": criterion,
                          "n_expected_pairs": len(group), "n_pairs": count,
                          "coverage": count / len(group) if len(group) else None,
                          "exact_agreement": float((paired == 0).mean()) if count else None,
                          "signed_difference_judge_minus_reference": float(paired.mean()) if count else None,
                          "absolute_difference": float(paired.abs().mean()) if count else None})
    return table


def run_example() -> dict:
    packet = build_fixture()
    arms = {}
    for arm in ARMS:
        reference, judge = fixture_ratings(packet, arm)
        arms[arm] = {"reference_fixture": reference, "judge_fixture": judge,
                     "contract": synthetic_contract_check(packet, reference, judge),
                     "descriptive_table": descriptive_table(packet, reference, judge)}
    return {"synthetic_only": True, "human_review_count": 0, "live_calls": 0,
            "packet": packet, "arms": arms, "same_family_bias_note": SAME_FAMILY_BIAS_NOTE,
            "interpretation": "Correlation measures association, not score equality. Null correlation is undefined, not disagreement.",
            "partial_limit": "Shared evaluator requires all rows and four axes. Partial descriptive pairs only; no correlation or imputation."}


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
