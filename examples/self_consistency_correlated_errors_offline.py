"""Matched marginal accuracy, different joint errors; real cascade, synthetic IO.

Run: .venv/bin/python -m examples.self_consistency_correlated_errors_offline
"""
from __future__ import annotations

from collections import Counter
import hashlib
from itertools import combinations
import json

from eval.self_consistency_diagnostics import analyze_self_consistency_trace
from src.routers.cascade import TIERS, run_self_consistency_cascade


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fixed_fixture():
    """Fresh finite fixture. Gold/schedules fixed before any cascade execution.

    Six treatment rows plus two identical escalation/fallback controls. Each
    local vote position is correct twice in each regime, including controls.
    No random sampling, fitting, or fixture modification is performed.
    """
    gold = "42"
    schedules = []
    for i in range(8):
        schedules.append({"id": f"q{i}", "gold": gold,
                          "flash": [gold] * 3 if i != 7 else ["81", "82", "83"],
                          "pro": ["91", "92", gold] if i == 7 else [gold] * 3})
    dispersed = [[gold if j == i // 2 else str(10 + j) for j in range(3)]
                 for i in range(6)]
    concentrated = [["10"] * 3 for _ in range(4)] + [[gold] * 3 for _ in range(2)]
    controls = [["11", "12", "13"], ["21", "22", "23"]]
    return {"version": "matched-joint-errors-v1", "seed": None,
            "sampling": "fixed exhaustive finite construction; no RNG",
            "k": 3, "min_votes": 2, "temperature": 0.7,
            "metadata_by_tier": {
                "local": {"cost_usd": .001, "latency_s": 1},
                "flash": {"cost_usd": .01, "latency_s": 2},
                "pro": {"cost_usd": .1, "latency_s": 4}},
            "schedules": schedules,
            "local_by_regime": {"dispersed": dispersed + controls,
                                "concentrated": concentrated + controls}}


def _dependence(votes, schedules):
    pairs = list(combinations(range(3), 2))
    correct = [sum(row[j] == s["gold"] for row, s in zip(votes, schedules))
               for j in range(3)]
    both_wrong, same_wrong = [], []
    for a, b in pairs:
        both_wrong.append(sum(row[a] != s["gold"] and row[b] != s["gold"]
                              for row, s in zip(votes, schedules)))
        same_wrong.append(sum(row[a] == row[b] and row[a] != s["gold"]
                              for row, s in zip(votes, schedules)))
    return {"correct_by_position": correct, "position_denominator": len(votes),
            "pairs": [list(p) for p in pairs], "both_wrong_by_pair": both_wrong,
            "same_wrong_by_pair": same_wrong, "pair_denominator": len(votes)}


def run_example():
    fixture = fixed_fixture()
    before = canonical_json(fixture)
    rows, summaries = [], []
    for regime, votes in fixture["local_by_regime"].items():
        regime_rows = []
        for local, schedule in zip(votes, fixture["schedules"]):
            counts = Counter()
            prompt_text = "synthetic matched-errors: " + schedule["id"]

            def generate(*, tier, prompt, temperature):
                assert prompt == prompt_text and temperature == fixture["temperature"]
                index = counts[tier]
                counts[tier] += 1
                responses = local if tier == "local" else schedule[tier]
                return responses[index], dict(fixture["metadata_by_tier"][tier])

            result = run_self_consistency_cascade(
                generate, prompt_text, k=fixture["k"], min_votes=fixture["min_votes"],
                temperature=fixture["temperature"])
            diag = analyze_self_consistency_trace(result, k=3, min_votes=2)
            fallback = diag["acceptance_reason"] == "pro_fallback"
            # Exact synthetic numeric strings; no consensus-derived gold/judging.
            correct = result["answer"] == schedule["gold"]
            row = {"regime": regime, "id": schedule["id"], "gold": schedule["gold"],
                   "correct": correct, "accepted_correct": not fallback and correct,
                   "accepted_wrong": not fallback and not correct,
                   "escalated": counts["flash"] > 0, "fallback": fallback,
                   "calls_by_tier": {t: counts[t] for t in TIERS}, "result": result}
            # Reconcile metadata against every dispatched call, not wall clock.
            for field in ("cost_usd", "latency_s"):
                trace_total = sum(step[field] for step in result["trace"])
                assert abs(result[field] - trace_total) < 1e-12
                assert abs(diag[field] - trace_total) < 1e-12
            assert result["calls_count"] == sum(counts.values())
            regime_rows.append(row)
        n = len(regime_rows)
        summary = {"regime": regime, "n_queries": n,
                   "local_dependence": _dependence(votes, fixture["schedules"])}
        for name in ("accepted_correct", "accepted_wrong", "escalated", "fallback"):
            count = sum(r[name] for r in regime_rows)
            summary[name] = {"count": count, "denominator": n, "rate": count / n}
        accepted = sum(r["accepted_correct"] or r["accepted_wrong"] for r in regime_rows)
        summary["wrong_given_accepted"] = {
            "count": summary["accepted_wrong"]["count"], "denominator": accepted,
            "rate": summary["accepted_wrong"]["count"] / accepted if accepted else None}
        summary["final_correct"] = {"count": sum(r["correct"] for r in regime_rows),
                                    "denominator": n}
        summary["calls_by_tier"] = {t: sum(r["calls_by_tier"][t] for r in regime_rows)
                                     for t in TIERS}
        for field in ("calls_count", "cost_usd", "latency_s"):
            summary[field] = sum(r["result"][field] for r in regime_rows)
        summaries.append(summary)
        rows.extend(regime_rows)
    assert canonical_json(fixture) == before
    return {"data_kind": "synthetic", "fixture": fixture,
            "fixture_sha256": hashlib.sha256(before.encode()).hexdigest(),
            "cost_basis": "synthetic modeled USD; not billed",
            "latency_basis": "sum of synthetic serial call seconds; not measured",
            "limitation": "Constructed dependence, not an estimate of real model correlation "
                          "or real accuracy. Only the production cascade code is exercised.",
            "summaries": summaries, "rows": rows}


if __name__ == "__main__":
    print(json.dumps(run_example(), indent=2, allow_nan=False))
