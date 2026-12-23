"""Fixed cross-tier error coupling; real cascade runtime, no model client.

Run: .venv/bin/python -m examples.cascade_cross_tier_dependence_offline
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import hashlib
import json

from src.routers import cascade


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fixed_fixture():
    """All gold and potential response tapes declared before any dispatch."""
    return {
        "version": "cross-tier-dependence-v1",
        "parameters": {"k": 3, "min_votes": 2, "temperature": .7},
        "items": [{"id": f"q{i:02d}", "gold": "42",
                   "local": (["42", "42", "99"] if i < 2 else
                             ["99", "99", "42"] if i < 4 else ["42", "11", "12"]),
                   "pro": ["42", "42", "99"]} for i in range(8)],
        "flash_pool": [["42", "42", "99"] for _ in range(4)]
                      + [["99", "99", "42"] for _ in range(2)]
                      + [["11", "12", "42"] for _ in range(2)],
        "flash_permutations": {"complementary": [4, 5, 6, 7, 0, 1, 2, 3],
                               "overlapping": list(range(8))},
        "metadata_by_tier": {
            "local": {"cost_usd": .001, "latency_s": 1.},
            "flash": {"cost_usd": .01, "latency_s": 2.},
            "pro": {"cost_usd": .1, "latency_s": 4.}},
    }


def fraction(count, denominator):
    return {"count": count, "denominator": denominator,
            "rate": count / denominator if denominator else None}


def tape_diagnostics(tapes, items):
    """Potential outcomes, NOT dispatched inference or ledger calls."""
    answers = [cascade.majority_consensus(tape, min_votes=2) for tape in tapes]
    return {
        "consensus": fraction(sum(a is not None for a in answers), len(items)),
        "consensus_correct": fraction(sum(a == item["gold"] for a, item in zip(answers, items)), len(items)),
        "vote_correct_by_position": [fraction(sum(t[j] == item["gold"] for t, item in zip(tapes, items)), len(items)) for j in range(3)],
        "vote_shapes": dict(Counter(str(sorted(Counter(t).values(), reverse=True)) for t in tapes)),
    }


def run_example(fixture=None):
    fixture = fixed_fixture() if fixture is None else fixture
    before = canonical(fixture)
    # Complete, hashed fixture is frozen before either regime executes.
    fixture_hash = hashlib.sha256(before.encode()).hexdigest()
    rows, summaries, marginals = [], [], {}
    items = fixture["items"]
    for regime, permutation in fixture["flash_permutations"].items():
        assert sorted(permutation) == list(range(len(items)))
        tapes = [{"local": item["local"], "flash": fixture["flash_pool"][permutation[i]],
                  "pro": item["pro"]} for i, item in enumerate(items)]
        marginals[regime] = {tier: tape_diagnostics([t[tier] for t in tapes], items)
                             for tier in cascade.TIERS}
        regime_rows = []
        for item, tape in zip(items, tapes):
            counts, ledger = Counter(), []

            def generate(*, tier, prompt, temperature):
                assert prompt == item["id"]
                assert temperature == fixture["parameters"]["temperature"]
                vote = counts[tier]
                response = tape[tier][vote]
                metadata = deepcopy(fixture["metadata_by_tier"][tier])
                counts[tier] += 1
                ledger.append({"id": item["id"], "tier": tier, "vote": vote,
                               "response": response, **metadata})
                return response, metadata

            result = cascade.run_self_consistency_cascade(generate, item["id"], **fixture["parameters"])
            normalized = [{k: call[k] for k in ("tier", "response", "cost_usd", "latency_s")} for call in ledger]
            assert normalized == result["trace"]
            assert result["calls_count"] == len(ledger)
            assert result["tiers_invoked"] == [c["tier"] for c in ledger]
            for field in ("cost_usd", "latency_s"):
                assert abs(result[field] - sum(c[field] for c in ledger)) < 1e-12
            row = {"regime": regime, "id": item["id"], "gold": item["gold"],
                   "correct": result["answer"] == item["gold"],
                   "flash_consensus_answer": cascade.majority_consensus(tape["flash"]),
                   "flash_dispatched": counts["flash"] > 0,
                   "pro_dispatched": counts["pro"] > 0,
                   "result": result, "ledger": ledger}
            regime_rows.append(row)
        escalated = [r for r in regime_rows if r["flash_dispatched"]]
        pro_rows = [r for r in regime_rows if r["pro_dispatched"]]
        summaries.append({
            "regime": regime,
            "flash_correct_all_potential": marginals[regime]["flash"]["consensus_correct"],
            "flash_correct_given_escalated": fraction(sum(r["flash_consensus_answer"] == r["gold"] for r in escalated), len(escalated)),
            "pro_correct_given_escalated": fraction(sum(r["correct"] for r in pro_rows), len(pro_rows)),
            "final_correct": fraction(sum(r["correct"] for r in regime_rows), len(items)),
            "escalated_ids": [r["id"] for r in escalated],
            "calls_by_tier": dict(Counter(c["tier"] for r in regime_rows for c in r["ledger"])),
            **{field: sum(r["result"][field] for r in regime_rows) for field in ("calls_count", "latency_s", "cost_usd")},
        })
        rows.extend(regime_rows)
    assert canonical(fixture) == before
    return {"data_kind": "synthetic", "fixture": deepcopy(fixture), "fixture_sha256": fixture_hash,
            "potential_marginals": marginals, "rows": rows, "summaries": summaries,
            "cost_basis": "synthetic USD, not billing; actual price/usage unknown",
            "latency_basis": "sum of synthetic serial seconds, not wall-clock measurement",
            "limitation": "Constructed cross-tier dependence, not a real-model accuracy estimate. No client, fitting or threshold changes."}


if __name__ == "__main__":
    print(json.dumps(run_example(), indent=2, allow_nan=False))
