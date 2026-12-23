"""Paired synthetic schedules through the two existing cascade runtimes.

Run: .venv/bin/python -m examples.cascade_policy_comparison_offline
No client, network, RNG, real labels, wall-clock timing, or billed prices.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math

import pandas as pd

from eval.self_consistency_diagnostics import analyze_self_consistency_trace
from src.routers.cascade import run_self_consistency_cascade, run_self_verify_cascade


LIMITATION = (
    "Specified synthetic schedules only, not a real-world policy ranking. "
    "Consensus and self-Verify acceptance are not mathematical proof. "
    "Telemetry is synthetic per-dispatch metadata, not wall-clock time or billing. "
    "Validation experiments remain pending."
)


def fixed_fixture() -> dict:
    """Return independently declared A/B schedules on the same explicit questions."""
    def a(*batches):
        return [dict(tier=tier, kind="solve", response=response,
                     meta=dict(cost_usd=cost, latency_s=latency))
                for (tier, cost, latency), batch in zip(
                    (("local", .001, 1.), ("flash", .01, 2.), ("pro", .1, 4.)), batches)
                for response in batch]

    def b(*pairs, pro=None):
        calls = []
        for tier, pair, cost, latency in zip(
                ("local", "flash"), pairs, (.001, .01), (1., 2.)):
            for kind, response in zip(("solve", "verify"), pair):
                calls.append(dict(tier=tier, kind=kind, response=response,
                                  meta=dict(cost_usd=cost, latency_s=latency)))
        if pro is not None:
            calls.append(dict(tier="pro", kind="solve", response=pro,
                              meta=dict(cost_usd=.1, latency_s=4.)))
        return calls

    scenarios = [
        dict(id="local_correct", question="Tính 2 + 2.", gold="4",
             schedules=dict(A=a(["4", "4", "5"]), B=b(("4", "CÓ")))),
        dict(id="flash_correct", question="Tính 3 + 3.", gold="6",
             schedules=dict(A=a(["1", "2", "3"], ["6", "6", "7"]),
                            B=b(("5", "KHÔNG"), ("6", "CÓ")))),
        dict(id="pro_fallback_wrong", question="Tính 6 × 7.", gold="42",
             schedules=dict(A=a(["1", "2", "3"], ["4", "5", "6"], ["7", "8", "9"]),
                            B=b(("40", "KHÔNG"), ("43", "KHÔNG"), pro="41"))),
        dict(id="missing_telemetry", question="Tính 4 + 4.", gold="8",
             schedules=dict(A=a(["8", "8", "9"]), B=b(("8", "CÓ")))),
        dict(id="false_acceptance", question="Tính 5 + 5.", gold="10",
             schedules=dict(A=a(["11", "11", "10"]), B=b(("11", "CÓ")))),
        dict(id="different_paths", question="Tính 7 + 7.", gold="14",
             schedules=dict(A=a(["14", "14", "15"]),
                            B=b(("13", "KHÔNG"), ("14", "CÓ")))),
    ]
    # Partial A telemetry versus entirely absent B telemetry; neither is zero.
    scenarios[3]["schedules"]["A"][1]["meta"] = {}
    for call in scenarios[3]["schedules"]["B"]:
        call["meta"] = {}
    return dict(version="synthetic-paired-cascade-v1", sampling="fixed; no RNG",
                self_consistency=dict(k=3, min_votes=2, temperature=.7), scenarios=scenarios)


class ScheduledGenerator:
    """Strict fake transport with a separate dispatch ledger (not runner trace)."""

    def __init__(self, question, schedule, policy):
        self.question = question
        self.schedule = deepcopy(schedule)
        self.policy = policy
        self.log = []

    def __call__(self, *, tier, prompt, **kwargs):
        index = len(self.log)
        if index >= len(self.schedule):
            raise AssertionError("unexpected extra dispatch")
        expected = self.schedule[index]
        assert tier == expected["tier"]
        assert kwargs == ({"temperature": .7} if self.policy == "A" else {})
        if expected["kind"] == "verify":
            previous = self.log[-1]
            assert previous["tier"] == tier and previous["kind"] == "solve"
            assert self.question in prompt and previous["response"] in prompt
            assert prompt != self.question
        else:
            assert prompt == self.question
        self.log.append({**deepcopy(expected), "prompt": prompt, "kwargs": kwargs})
        return expected["response"], deepcopy(expected["meta"])

    def finish(self):
        assert len(self.log) == len(self.schedule), "unused scheduled calls"


def ledger_totals(log: list[dict]) -> dict:
    """Sum independently from fake transport log, not runner aggregates/trace."""
    out = dict(calls_count=len(log))
    for key, known_key, unknown_key in (
            ("cost_usd", "known_cost_usd", "unknown_cost_count"),
            ("latency_s", "known_latency_s", "unknown_latency_count")):
        values = [call["meta"].get(key) for call in log]
        known = [x for x in values if isinstance(x, (int, float))
                 and not isinstance(x, bool) and math.isfinite(x) and x >= 0]
        out[known_key] = sum(known) if known else None
        out[unknown_key] = len(values) - len(known)
        out[key] = sum(known) if known and len(known) == len(values) else None
    return out


def _check_aggregate(result: dict, independent: dict) -> None:
    for key in ("calls_count", "cost_usd", "latency_s", "known_latency_s", "unknown_latency_count"):
        expected, actual = independent[key], result[key]
        if expected is None:
            assert actual is None, key
        else:
            assert actual is not None and math.isclose(actual, expected, abs_tol=1e-12), key


def comparison_tables(payload: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Object dtype retains unknowns as None, including fully missing deltas."""
    return (pd.DataFrame(payload["rows"], dtype=object),
            pd.DataFrame(payload["paired"], dtype=object))


def run_example() -> dict:
    fixture = fixed_fixture()
    encoded = json.dumps(fixture, sort_keys=True, ensure_ascii=False, allow_nan=False)
    rows, ledgers, paired = [], [], []
    for scenario in fixture["scenarios"]:
        by_policy = {}
        for policy in ("A", "B"):
            generate = ScheduledGenerator(scenario["question"], scenario["schedules"][policy], policy)
            if policy == "A":
                result = run_self_consistency_cascade(
                    generate, scenario["question"], **fixture["self_consistency"])
            else:
                result = run_self_verify_cascade(generate, scenario["question"])
            generate.finish()
            independent = ledger_totals(generate.log)
            _check_aggregate(result, independent)
            assert result["tiers_invoked"] == [call["tier"] for call in generate.log]
            if policy == "A":
                reason = analyze_self_consistency_trace(result, k=3, min_votes=2)["acceptance_reason"]
            else:
                reason = "pro_fallback" if result["final_tier"] == "pro" else "self_verify_yes"
            row = dict(id=scenario["id"], policy=policy, question=scenario["question"],
                       synthetic_gold=scenario["gold"], answer=result["answer"],
                       correct=result["answer"] == scenario["gold"],
                       final_tier=result["final_tier"], acceptance_reason=reason,
                       accepted_by_policy=reason != "pro_fallback", **independent)
            rows.append(row)
            by_policy[policy] = row
            ledgers.append(dict(id=scenario["id"], policy=policy, calls=generate.log))
        pair = dict(id=scenario["id"])
        for key in ("final_tier", "calls_count", "cost_usd", "latency_s", "correct"):
            av, bv = by_policy["A"][key], by_policy["B"][key]
            pair[f"A_{key}"], pair[f"B_{key}"] = av, bv
            if key in ("calls_count", "cost_usd", "latency_s"):
                pair[f"delta_B_minus_A_{key}"] = None if av is None or bv is None else bv - av
        paired.append(pair)
    summaries = []
    for policy in ("A", "B"):
        calls = [call for ledger in ledgers if ledger["policy"] == policy for call in ledger["calls"]]
        summaries.append(dict(policy=policy, scenarios_count=len(fixture["scenarios"]),
                              **ledger_totals(calls)))
    return dict(data_kind="synthetic", fixture=fixture,
                input_sha256=hashlib.sha256(encoded.encode()).hexdigest(), limitation=LIMITATION,
                rows=rows, paired=paired, policy_summaries=summaries, dispatch_ledgers=ledgers)


if __name__ == "__main__":
    # Strict JSON stdout is suitable for redirection; pandas tables via comparison_tables.
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
