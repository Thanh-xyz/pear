"""Fixed selective-missingness witnesses using the unchanged production cascade.

Run with .venv/bin/python -m examples.self_consistency_vote_missingness_offline
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json

import pandas as pd

from eval.self_consistency_diagnostics import analyze_self_consistency_trace
from src.routers.cascade import _answer, majority_consensus, run_self_consistency_cascade


def fixed_fixture():
    """Fresh locked construction: no RNG, dataset, model client or fitted choices."""
    return {
        "version": "selective-missingness-v1", "k": 3, "min_votes": 2,
        "latent_votes": ["42", "42", "9"], "synthetic_gold": "42",
        "cases": [
            {"id": "drop_wrong", "local": ["42", "42", None], "gold": "42"},
            {"id": "drop_correct", "local": [None, "42", "9"], "gold": "42"},
            {"id": "singleton", "local": ["42", "", None], "gold": "42"},
            {"id": "unextractable", "local": ["", None, {}], "gold": "42",
             "fallback": True},
            {"id": "unknown_gold", "local": ["7", "7", None], "gold": None},
            {"id": "prose_fallback", "local": ["no numeric result available", "", None],
             "gold": None},
        ],
        "latency_s_by_tier": {"local": 1, "flash": 2, "pro": 4},
    }


def tier_table(output):
    """Object dtype keeps unknown correctness/ratios as None, never false/zero."""
    return pd.DataFrame(output["rows"], dtype=object)


def run_example():
    fixture = fixed_fixture()
    locked = json.dumps(fixture, sort_keys=True, allow_nan=False)
    rows, runs = [], []
    for case in fixture["cases"]:
        calls = Counter()

        def generate(*, tier, prompt, temperature):
            assert prompt == "synthetic missingness " + case["id"]
            assert temperature == .7
            index = calls[tier]
            calls[tier] += 1
            batch = (case["local"] if tier == "local" else
                     ["", None, {}] if case.get("fallback") else ["42"] * 3)
            return batch[index], {"latency_s": fixture["latency_s_by_tier"][tier]}

        result = run_self_consistency_cascade(
            generate, "synthetic missingness " + case["id"], k=3, min_votes=2)
        diag = analyze_self_consistency_trace(result)
        assert result["calls_count"] == sum(calls.values())
        assert result["latency_s"] == sum(s["latency_s"] for s in result["trace"])
        for index, diagnostic in enumerate(diag["rows"]):
            batch = [s["response"] for s in result["trace"][index * 3:(index + 1) * 3]]
            answers = [_answer(response) for response in batch]
            votes = [answer for answer in answers if answer is not None]
            counts = Counter(votes)
            winner = max(counts, key=counts.get) if counts else None
            matching = counts[winner] if winner is not None else 0
            consensus = majority_consensus(batch, min_votes=2)
            assert diagnostic["max_votes"] == matching
            assert diagnostic["nonempty_votes"] == len(votes)
            assert (consensus is not None) == (matching >= 2)
            gold = case["gold"]
            correct_votes = None if gold is None else sum(v == gold for v in votes)
            rows.append({
                "id": case["id"], "tier": diagnostic["tier"],
                "requested_calls": 3, "observed_calls": len(batch),
                "extractable_votes": len(votes), "missing_votes": 3 - len(votes),
                "matching_votes": matching, "min_votes": 2,
                "coverage_denominator": 3, "extraction_coverage": len(votes) / 3,
                "agreement_denominator": len(votes),
                "agreement_fraction": matching / len(votes) if votes else None,
                "matching_requested_fraction": matching / 3,
                "accepted": consensus is not None,
                "escalated": diagnostic["tier"] != "pro" and consensus is None,
                "pro_fallback": diagnostic["pro_fallback"],
                "winner": winner, "correct_votes": correct_votes,
                "correctness_denominator": len(votes) if gold is not None else None,
                "observed_vote_accuracy": (correct_votes / len(votes)
                                           if gold is not None and votes else None),
                "winner_correct": winner == gold if winner is not None and gold is not None else None,
                "final_correct": (result["answer"] == gold
                                  if result["answer"] is not None and gold is not None else None),
                "cumulative_calls": diagnostic["cumulative_calls_count"],
                "cumulative_latency_s": diagnostic["cumulative_latency_s"],
                "cumulative_cost_usd": diagnostic["cumulative_cost_usd"],
            })
        runs.append({"id": case["id"], "result": result})
    local = {r["id"]: r for r in rows if r["tier"] == "local"}
    selection = []
    for name in ("drop_wrong", "drop_correct"):
        row = local[name]
        selection.append({"schedule": name, "latent_correct_votes": 2,
                          "latent_denominator": 3, "latent_vote_accuracy": 2 / 3,
                          "missing_votes": row["missing_votes"],
                          "observed_correct_votes": row["correct_votes"],
                          "observed_denominator": row["extractable_votes"],
                          "observed_vote_accuracy": row["observed_vote_accuracy"],
                          "selection_bias": row["observed_vote_accuracy"] - 2 / 3,
                          "local_accepted": row["accepted"],
                          "final_correct": row["final_correct"]})
    assert json.dumps(fixture, sort_keys=True, allow_nan=False) == locked
    return {"data_kind": "synthetic", "fixture": fixture,
            "fixture_sha256": hashlib.sha256(locked.encode()).hexdigest(),
            "rows": rows, "selection": selection, "runs": runs,
            "denominators": {
                "requested_calls": "k=3 per invoked tier; not a nine-call reservation",
                "observed_calls": "generator returns recorded, including empty/invalid payloads",
                "extractable_votes": "non-null production _answer, including raw-text fallback",
                "matching_votes": "largest normalized answer group; absolute min_votes=2",
                "correctness": "fixed synthetic gold; absent answer/gold remains null"},
            "limitations": "Finite synthetic witnesses, not val results or real accuracy. "
            "Missingness is response-level, not a transport exception. Latency is synthetic "
            "serial metadata; price/usage unknown. No policy or threshold changes."}


if __name__ == "__main__":
    output = run_example()
    print(tier_table(output).to_string(index=False))
    print(json.dumps({"fixture_sha256": output["fixture_sha256"],
                      "selection": output["selection"]}, indent=2, allow_nan=False))
