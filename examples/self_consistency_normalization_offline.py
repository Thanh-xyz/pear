"""Synthetic normalization diagnostics through the public consensus API only."""
from __future__ import annotations

import hashlib
from itertools import combinations
import json

from src.routers.cascade import majority_consensus


def fixed_fixture() -> dict:
    """Oracle classes are literal scenario-local conventions, not parser output."""
    specifications = [
        ("presentation", [("42", "forty_two"), (r"\boxed{42}", "forty_two"),
                          (" 42. ", "forty_two")]),
        ("numeric_notation", [("0.5", "half"), (r"\frac{1}{2}", "half"),
                              ("0.50", "half")]),
        ("sign", [("-7", "negative"), ("7", "positive"), ("+7", "positive")]),
        ("units", [("5 cm", "length"), ("5 m", "other_length"), ("5cm", "length")]),
        ("percent", [("50%", "percent"), ("50", "scalar"), (r"50\%", "percent")]),
        ("empty_unparseable", [("", "missing"), ("   ", "missing"),
                                (r"\boxed{", "malformed")]),
        ("no_majority", [("11", "eleven"), ("22", "twenty_two"), ("33", "thirty_three")]),
    ]
    return {"version": "synthetic-normalization-v1", "k": 3, "min_votes": 2,
            "scenarios": [{"scenario_id": name, "votes": [
                {"vote_id": f"{name}-{i}", "raw_response": raw,
                 "oracle_equivalence_class": oracle}
                for i, (raw, oracle) in enumerate(votes, 1)]}
                for name, votes in specifications]}


def analyze_scenario(scenario: dict) -> dict:
    """Observe singleton normalization; never reproduce production extraction."""
    votes = [dict(vote, normalized_answer=majority_consensus(
        [vote["raw_response"]], min_votes=1)) for vote in scenario["votes"]]
    identifiers = [vote["vote_id"] for vote in votes]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("vote_id must be unique within each scenario")
    clusters = {}
    for vote in votes:
        answer = vote["normalized_answer"]
        if answer is not None:
            clusters.setdefault(answer, []).append(vote["vote_id"])
    merges, splits, excluded_pairs = [], [], []
    for left, right in combinations(votes, 2):
        pair = sorted([left["vote_id"], right["vote_id"]])
        if left["normalized_answer"] is None or right["normalized_answer"] is None:
            excluded_pairs.append(pair)
            continue
        oracle_same = left["oracle_equivalence_class"] == right["oracle_equivalence_class"]
        observed_same = left["normalized_answer"] == right["normalized_answer"]
        if observed_same and not oracle_same:
            merges.append(pair)
        if oracle_same and not observed_same:
            splits.append(pair)
    return {"scenario_id": scenario["scenario_id"], "votes": votes,
            "clusters": [{"normalized_answer": answer, "members": sorted(members),
                          "size": len(members)} for answer, members in sorted(clusters.items())],
            "excluded_vote_ids": sorted(v["vote_id"] for v in votes if v["normalized_answer"] is None),
            "excluded_pairs": sorted(excluded_pairs),
            "false_merge_pairs": sorted(merges), "false_split_pairs": sorted(splits),
            "false_merge_count": len(merges), "false_split_count": len(splits),
            "consensus": majority_consensus([v["raw_response"] for v in votes], min_votes=2)}


def run_example() -> dict:
    fixture = fixed_fixture()
    encoded = json.dumps(fixture, sort_keys=True, allow_nan=False, separators=(",", ":"))
    rows = [analyze_scenario(scenario) for scenario in fixture["scenarios"]]
    return {"data_kind": "synthetic", "fixture_version": fixture["version"],
            "input_sha256": hashlib.sha256(encoded.encode()).hexdigest(),
            "k": fixture["k"], "min_votes": fixture["min_votes"], "scenarios": rows,
            "summary": {"scenario_count": len(rows), "vote_count": sum(len(r["votes"]) for r in rows),
                        "false_merge_pairs": sum(r["false_merge_count"] for r in rows),
                        "false_split_pairs": sum(r["false_split_count"] for r in rows)},
            "limitation": "Fixture equivalence only; not mathematical correctness or cascade quality. "
                          "Null probes are excluded, not an answer cluster; malformed text may survive fallback.",
            "cost_usd": None, "latency_s": None}


if __name__ == "__main__":
    print(json.dumps(run_example(), indent=2, allow_nan=False))
