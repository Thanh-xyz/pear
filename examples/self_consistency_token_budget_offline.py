"""Synthetic output-token accounting, not a production routing policy.

Run: .venv/bin/python -m examples.self_consistency_token_budget_offline
"""
from __future__ import annotations

import hashlib
import json
import math

from src.routers.cascade import majority_consensus


def fixed_fixture() -> dict:
    """Gold, ordered tapes and assumed price are locked before replay."""
    votes = {"q1": ["42", "42", "0"], "q2": ["0", "0", "7"],
             "q3": ["1", "2", "2"]}
    return {
        "version": "synthetic-token-budget-v1", "data_kind": "synthetic",
        "questions": {"q1": "6 * 7?", "q2": "3 + 4?", "q3": "1 + 1?"},
        "correctness_table": {"q1": "42", "q2": "7", "q3": "2"},
        "correctness_kind": "synthetic_assumed_not_independent_review",
        "price_kind": "assumed_output_only_not_provider_pricing",
        "output_usd_per_million": 2.0,
        "k": 3, "min_votes": 2, "token_budget_per_question": 30,
        "schedules": {
            name: {qid: [{"response": answer, "output_tokens": length}
                         for answer in answers] for qid, answers in votes.items()}
            for name, length in (("short", 10), ("long", 30))
        },
    }


def _positive_int(value, name):
    if type(value) is not int or value < 1:
        raise ValueError(f"{name} must be a positive integer")


def replay(tape, *, k=3, min_votes=2, token_budget=None, price=None) -> dict:
    """Consume only the observed prefix; gold is deliberately not an argument.

    Budget is a soft stop-after-completion threshold. Dispatch while observed
    total < budget, then charge/include the entire completed response, even if
    it crosses the threshold. Unknown usage stops budget replay fail-closed.
    Never inspect the next entry's usage to decide dispatch. k is a safety cap;
    neither mode uses consensus early stopping (isolate the budget variable).
    """
    _positive_int(k, "k")
    _positive_int(min_votes, "min_votes")
    if min_votes > k:
        raise ValueError("min_votes must not exceed k")
    if token_budget is not None:
        _positive_int(token_budget, "token_budget")
    if price is not None and (isinstance(price, bool) or not isinstance(price, (int, float))
                              or not math.isfinite(price) or price < 0):
        raise ValueError("price must be finite nonnegative or unknown")
    ledger, responses = [], []
    total, known, unknown = 0, 0, 0
    stop = "tape_exhausted"
    iterator = iter(tape)
    while True:
        if len(ledger) >= k:
            stop = "call_cap"
            break
        if token_budget is not None and (total is None or total >= token_budget):
            stop = "unknown_usage" if total is None else "token_threshold"
            break
        try:
            entry = next(iterator)
        except StopIteration:
            break
        usage = entry.get("output_tokens")
        if usage is not None and (type(usage) is not int or usage < 0):
            raise ValueError("output_tokens must be a nonnegative integer or unknown")
        response = entry["response"]
        if not isinstance(response, str):
            raise ValueError("response must be text")
        before = total
        unknown += int(usage is None)
        if usage is not None:
            known += usage
        total = None if unknown else known
        cost = None if usage is None or price is None else usage * price / 1_000_000
        ledger.append({"call": len(ledger) + 1, "response": response,
                       "observed_tokens_before_dispatch": before,
                       "output_tokens": usage, "cumulative_output_tokens": total,
                       "assumed_output_cost_usd": cost})
        responses.append(response)
    return {"answer": majority_consensus(responses, min_votes=min_votes),
            "calls": len(ledger), "output_tokens": total,
            "known_output_tokens": known if ledger else None,
            "unknown_token_calls": unknown, "ledger": ledger, "stop_reason": stop,
            "token_budget": token_budget,
            "overshoot_tokens": (max(0, total - token_budget)
                                 if total is not None and token_budget is not None else None),
            "assumed_output_cost_usd": (total * price / 1_000_000
                                        if total is not None and price is not None else None)}


def run_example() -> dict:
    fixture = fixed_fixture()
    encoded = json.dumps(fixture, sort_keys=True, separators=(",", ":"), allow_nan=False)
    rows, summaries = [], []
    for schedule, tapes in fixture["schedules"].items():
        for mode in ("fixed_k", "token_threshold"):
            group = []
            for qid in fixture["questions"]:
                row = replay(tapes[qid], k=fixture["k"], min_votes=fixture["min_votes"],
                             token_budget=(fixture["token_budget_per_question"]
                                           if mode == "token_threshold" else None),
                             price=fixture["output_usd_per_million"])
                # Correctness joins AFTER all budget decisions, never inside replay.
                row.update(question_id=qid, schedule=schedule, mode=mode,
                           synthetic_correct=(row["answer"] == fixture["correctness_table"][qid]
                                              if row["answer"] is not None else None))
                group.append(row)
            covered = sum(r["answer"] is not None for r in group)
            correct = sum(r["synthetic_correct"] is True for r in group)
            summaries.append({
                "schedule": schedule, "mode": mode, "questions": len(group),
                "covered": covered, "coverage": covered / len(group),
                "synthetic_correct": correct,
                "synthetic_accuracy_covered": correct / covered if covered else None,
                "synthetic_correct_fraction_all": correct / len(group),
                "calls": sum(r["calls"] for r in group),
                "output_tokens": (sum(r["output_tokens"] for r in group)
                                  if all(r["output_tokens"] is not None for r in group) else None),
                "assumed_output_cost_usd": (
                    sum(r["assumed_output_cost_usd"] for r in group)
                    if all(r["assumed_output_cost_usd"] is not None for r in group) else None),
            })
            rows.extend(group)
    return {"fixture": fixture, "input_sha256": hashlib.sha256(encoded.encode()).hexdigest(),
            "rows": rows, "summaries": summaries,
            "limitation": "Synthetic only; output-only soft threshold, not a hard cap or live benchmark. "
                          "Input/reasoning tokens and real latency/pricing are unknown.",
            "real_latency_s": None, "real_cost_usd": None}


if __name__ == "__main__":
    print(json.dumps(run_example(), indent=2, allow_nan=False))
