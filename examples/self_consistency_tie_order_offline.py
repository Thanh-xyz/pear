"""Enumerate vote orders through production helpers, without a client or network.

Run: .venv/bin/python -m examples.self_consistency_tie_order_offline
"""
from __future__ import annotations

import hashlib
from itertools import permutations
import json

import pandas as pd

from src.routers.cascade import majority_consensus, run_self_consistency_cascade


def fixed_fixture() -> dict:
    """Finite exhaustive enumeration of distinct orders; no RNG is used."""
    return {
        "version": "tie-order-v1",
        "enumeration": "sorted distinct permutations of each local vote multiset",
        "prompt": "Synthetic vote-order demonstration; correctness is unknown.",
        "temperature": 0.7,
        "scenarios": [
            {"scenario": "unique_majority_k3", "votes": ["11", "11", "22"],
             "min_votes": 2},
            {"scenario": "unique_majority_k4", "votes": ["11", "11", "11", "22"],
             "min_votes": 2},
            {"scenario": "threshold_tie_k4", "votes": ["11", "11", "22", "22"],
             "min_votes": 2},
            {"scenario": "below_threshold_k3", "votes": ["11", "22", "33"],
             "min_votes": 2},
        ],
        "flash_answer": "99",
        "metadata": "absent; cost, latency and usage are unknown, not zero",
    }


def run_example() -> dict:
    """Return pandas table plus real cascade traces for each distinct order.

    Only local order varies. Flash supplies k identical synthetic answers if
    reached; any pro dispatch or excess sampling is a fixture error. This is
    not an alternate implementation of consensus or the cascade algorithm.
    """
    fixture = fixed_fixture()
    rows, traces = [], []
    for scenario in fixture["scenarios"]:
        votes = scenario["votes"]
        k, min_votes = len(votes), scenario["min_votes"]
        for index, order in enumerate(sorted(set(permutations(votes)))):
            schedule = [("local", answer) for answer in order]
            schedule += [("flash", fixture["flash_answer"])] * k
            calls = []

            def generate(*, tier, prompt, temperature):
                expected_tier, answer = schedule[len(calls)]
                assert tier == expected_tier
                assert prompt == fixture["prompt"]
                assert temperature == fixture["temperature"]
                calls.append((tier, answer))
                return answer, {}  # no measured metadata is invented

            local_consensus = majority_consensus(order, min_votes=min_votes)
            result = run_self_consistency_cascade(
                generate, fixture["prompt"], k=k, min_votes=min_votes,
                temperature=fixture["temperature"],
            )
            row_id = f'{scenario["scenario"]}:{index}'
            rows.append({
                "row_id": row_id, "scenario": scenario["scenario"],
                "vote_multiset": tuple(sorted(votes)), "order": order,
                "k": k, "min_votes": min_votes, "local_consensus": local_consensus,
                "answer": result["answer"], "final_tier": result["final_tier"],
                "calls_count": result["calls_count"], "correctness": None,
                "cost_usd": result["cost_usd"], "latency_s": result["latency_s"],
            })
            assert result["calls_count"] == len(calls)
            traces.append({"row_id": row_id, "result": result})
    encoded = json.dumps(fixture, sort_keys=True, separators=(",", ":"))
    return {"table": pd.DataFrame(rows), "traces": traces,
            "fixture": fixture,
            "input_sha256": hashlib.sha256(encoded.encode()).hexdigest()}


def main() -> None:
    result = run_example()
    print("Synthetic offline enumeration; consensus is NOT correctness.")
    print("Existing first-seen tie policy; no production policy changes.")
    print("input_sha256:", result["input_sha256"])
    print(result["table"].to_string(index=False))


if __name__ == "__main__":
    main()
