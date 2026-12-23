"""Fixed-tape, strict-majority prefix experiment; no production policy changes."""
from __future__ import annotations

from collections import Counter
import hashlib
from itertools import product
import json
from numbers import Integral

import pandas as pd

from src.routers.cascade import (
    TIERS, _answer, _result, _step, majority_consensus,
    run_self_consistency_cascade,
)


def validate(k, min_votes):
    for name, value in (("k", k), ("min_votes", min_votes)):
        if isinstance(value, bool) or not isinstance(value, Integral):
            raise ValueError(f"{name} must be an integer")
    if not 1 <= min_votes <= k or 2 * min_votes <= k:
        raise ValueError("requires strict-majority: k >= min_votes > k/2")


def run_prefix(generate_fn, prompt, *, k=3, min_votes=2):
    """Dispatch only observed prefixes; never inspect future responses or gold.

    On terminal pro, impossibility is not permission to change the legacy
    last-response fallback: continue to k if no consensus has been reached.
    """
    validate(k, min_votes)
    steps, decisions = [], []
    for tier in TIERS:
        counts = Counter()
        for index in range(k):
            response, meta = generate_fn(tier=tier, prompt=prompt, temperature=0.7)
            steps.append(_step(tier, response, meta))
            answer = _answer(response)
            if answer is not None:
                counts[answer] += 1
            remaining = k - index - 1
            leader = max(counts.values(), default=0)
            if leader >= min_votes:
                decisions.append({"tier": tier, "decision": "accept", "observed": index + 1,
                                  "remaining": remaining, "leader_count": leader})
                result = _result(steps, max(counts, key=counts.get), tier)
                result.update(decisions=decisions, acceptance="consensus")
                return result
            # Includes a previously unseen candidate, whose bound is remaining.
            if leader + remaining < min_votes and tier != "pro":
                decisions.append({"tier": tier, "decision": "escalate", "observed": index + 1,
                                  "remaining": remaining, "leader_count": leader})
                break
        else:
            if tier == "pro":
                decisions.append({"tier": tier, "decision": "fallback", "observed": k,
                                  "remaining": 0, "leader_count": leader})
                result = _result(steps, _answer(steps[-1]["response"]), tier)
                result.update(decisions=decisions, acceptance="fallback")
                return result
    raise AssertionError("unreachable")


def synthetic_tape(responses):
    """Per-call heterogeneous synthetic telemetry, in seconds and USD."""
    return {tier: [(response, {"latency_s": float((j + 1) * (i + 1)),
                              "cost_usd": (j + 1) * (i + 1) / 1000})
                   for i, response in enumerate(responses[tier])]
            for j, tier in enumerate(TIERS)}


def compare_tape(tape, *, k=3, min_votes=2):
    """Fresh independent cursors; baseline is the actual full-k cascade."""
    validate(k, min_votes)
    if set(tape) != set(TIERS) or any(len(tape[t]) != k for t in TIERS):
        raise ValueError("tape must contain exactly k entries for every tier")

    def execute(runner):
        cursors = Counter()

        def generate(*, tier, prompt, temperature):
            index = cursors[tier]
            cursors[tier] += 1
            return tape[tier][index]

        return runner(generate, "synthetic; correctness unknown", k=k, min_votes=min_votes)

    baseline = execute(run_self_consistency_cascade)
    prefix = execute(run_prefix)
    final_responses = [s[0] for s in tape[baseline["final_tier"]]]
    acceptance = ("consensus" if majority_consensus(final_responses, min_votes) is not None
                  else "fallback")
    equivalent = (baseline["answer"] == prefix["answer"]
                  and baseline["final_tier"] == prefix["final_tier"]
                  and acceptance == prefix["acceptance"])
    savings = {"calls": baseline["calls_count"] - prefix["calls_count"]}
    for field in ("cost_usd", "latency_s"):
        savings[field] = (baseline[field] - prefix[field]
                          if baseline[field] is not None and prefix[field] is not None else None)
    return {"baseline": baseline, "prefix": prefix, "equivalent": equivalent,
            "saved": savings}


def run_example():
    """Exhaust all 3^k strings at each tier, with rejecting predecessor tiers."""
    rows = []
    fixture = {"version": "prefix-v1", "alphabet": ["11", "22", ""],
               "configs": [[3, 2], [5, 3]], "tiers": list(TIERS),
               "telemetry": "latency=(tier_index+1)*(vote_index+1); cost=latency/1000"}
    for k, min_votes in fixture["configs"]:
        for varied_tier in TIERS:
            for votes in product(fixture["alphabet"], repeat=k):
                responses = {t: ([""] * k if TIERS.index(t) < TIERS.index(varied_tier)
                                 else ["22"] * k) for t in TIERS}
                responses[varied_tier] = list(votes)
                result = compare_tape(synthetic_tape(responses), k=k, min_votes=min_votes)
                rows.append({"k": k, "min_votes": min_votes, "varied_tier": varied_tier,
                             "votes": votes, "equivalent": result["equivalent"],
                             "baseline_calls": result["baseline"]["calls_count"],
                             "prefix_calls": result["prefix"]["calls_count"],
                             "saved_calls": result["saved"]["calls"],
                             "saved_cost_usd": result["saved"]["cost_usd"],
                             "saved_latency_s": result["saved"]["latency_s"]})
    table = pd.DataFrame(rows)
    summary = table.groupby(["k", "min_votes"], as_index=False).agg(
        cases=("equivalent", "size"), equivalent=("equivalent", "sum"),
        baseline_calls=("baseline_calls", "sum"), prefix_calls=("prefix_calls", "sum"),
        saved_calls=("saved_calls", "sum"), saved_cost_usd=("saved_cost_usd", "sum"),
        saved_latency_s=("saved_latency_s", "sum"))
    return {"fixture": fixture, "input_sha256": hashlib.sha256(
                json.dumps(fixture, sort_keys=True).encode()).hexdigest(),
            "table": table, "summary": summary}


if __name__ == "__main__":
    output = run_example()
    print("Synthetic fixed-tape only; no measured model latency or billed cost.")
    print(output["input_sha256"])
    print(output["summary"].to_string(index=False))
