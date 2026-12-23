"""Paired synthetic Way C execution; no clients, billing or network timing.

Run with .venv/bin/python -m examples.hybrid_cascade_comparison_offline.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math

import pandas as pd

from src.routers.cascade import run_self_verify_cascade
from src.routers.hybrid_cascade import run_hybrid_cascade

TIERS = ("local", "flash", "pro")
POLICIES = ("cascade", "hybrid")


def content_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False).encode()).hexdigest()


def fixed_fixture():
    """Each tier's response stream is identical across independently run policies."""
    scenarios = []
    for ident, decision, accept in (("local_0", 0, "local"),
                                    ("flash_1", 1, "flash"),
                                    ("hard_direct_2", 2, "pro"),
                                    ("easy_direct_2", 2, "local"),
                                    ("unknown_0", 0, "local")):
        streams = {}
        for tier, cost, latency in zip(TIERS, (.001, .01, .1), (1., 2., 4.)):
            responses = ["4"] if tier == "pro" else ["4", "CÓ" if tier == accept else "KHÔNG"]
            streams[tier] = [dict(response=response, meta=dict(cost_usd=cost, latency_s=latency))
                             for response in responses]
        if ident == "unknown_0":
            streams["local"][1]["meta"] = {}
        scenario = dict(id=ident, question=f"Synthetic {ident}: tính 2 + 2.",
                        predictive_tier=decision, streams=streams,
                        router=dict(cost_usd=.0005, latency_s=.125))
        scenario["sha256"] = content_hash(scenario)
        scenarios.append(scenario)
    return dict(version="hybrid-paired-v1", synthetic_only=True,
                threshold=.5, threshold_role="fixed fixture argument, not deployment selection",
                scenarios=scenarios)


class ScheduledGenerator:
    """Isolated per-policy/per-question transport and independent call ledger."""

    def __init__(self, scenario):
        self.scenario = deepcopy(scenario)
        self.positions = dict.fromkeys(TIERS, 0)
        self.log = []

    def __call__(self, *, tier, prompt):
        position = self.positions[tier]
        stream = self.scenario["streams"][tier]
        assert position < len(stream), "unexpected extra call"
        entry = deepcopy(stream[position])
        question = self.scenario["question"]
        if position == 0:
            assert prompt == question
        else:
            assert tier != "pro" and question in prompt
            assert stream[0]["response"] in prompt and prompt != question
        self.positions[tier] += 1
        self.log.append(dict(tier=tier, position=position, prompt=prompt, **entry))
        return entry["response"], deepcopy(entry["meta"])


class FixtureRouter:
    def __init__(self, scenario):
        self.scenario = deepcopy(scenario)
        self.log = []

    def route(self, prompts, *, threshold):
        assert prompts == [self.scenario["question"]] and threshold == .5
        self.log.append(deepcopy(self.scenario["router"]))
        return [self.scenario["predictive_tier"]]


def total(values):
    """An incomplete measurement is unknown, not the sum of its known subset."""
    values = list(values)
    return sum(values) if values and all(v is not None for v in values) else None


def ledger_totals(calls):
    out = dict(calls_count=len(calls))
    out.update({f"calls_{tier}": sum(call["tier"] == tier for call in calls) for tier in TIERS})
    for key in ("cost_usd", "latency_s"):
        values = [call["meta"].get(key) for call in calls]
        out[key] = total(values)
        known = [v for v in values if v is not None]
        out[f"known_{key}"] = total(known)
        out[f"unknown_{key}_count"] = len(values) - len(known)
    return out


def reconcile(result, calls, *, hybrid):
    """Check full per-call trace plus totals against transport, not itself."""
    steps = result["trace"]["model_steps"] if hybrid else result["trace"]
    assert len(steps) == len(calls) == result["calls_count"]
    assert result["tiers_invoked"] == [call["tier"] for call in calls]
    assert result["final_tier"] == calls[-1]["tier"]
    for step, call in zip(steps, calls):
        assert step["tier"] == call["tier"] and step["response"] == call["response"]
        for key in ("cost_usd", "latency_s"):
            assert step[key] == call["meta"].get(key)
    independent = ledger_totals(calls)
    for result_key, ledger_key in (("cost_usd", "cost_usd"),
                                    ("model_latency_s" if hybrid else "latency_s", "latency_s")):
        actual, expected = result[result_key], independent[ledger_key]
        assert actual is None if expected is None else actual is not None and math.isclose(actual, expected)
    return independent


def run_example():
    fixture = fixed_fixture()
    rows, paired, ledgers, router_ledgers = [], [], [], []
    for scenario in fixture["scenarios"]:
        by_policy = {}
        for policy in POLICIES:
            generate = ScheduledGenerator(scenario)
            router = FixtureRouter(scenario)
            if policy == "hybrid":
                ticks = iter((0., scenario["router"]["latency_s"]))
                result = run_hybrid_cascade(router, scenario["question"], threshold=fixture["threshold"],
                                            generate_fn=generate, cascade_fn=run_self_verify_cascade,
                                            clock=lambda: next(ticks))
                branch = result["execution_branch"]
                assert len(router.log) == 1
                overhead = total(call["latency_s"] for call in router.log)
                router_cost = total(call["cost_usd"] for call in router.log)
                assert result["router_latency_s"] == overhead
            else:
                result = run_self_verify_cascade(generate, scenario["question"])
                branch, overhead, router_cost = "cascade", 0., 0.
                assert not router.log
            independent = reconcile(result, generate.log, hybrid=policy == "hybrid")
            model_latency = independent.pop("latency_s")
            model_cost = independent.pop("cost_usd")
            row = dict(id=scenario["id"], sha256=scenario["sha256"], policy=policy,
                       synthetic_only=True, branch=branch, final_tier=result["final_tier"],
                       predictive_tier=scenario["predictive_tier"] if policy == "hybrid" else None,
                       model_cost_usd=model_cost, model_latency_s=model_latency,
                       router_cost_usd=router_cost, router_latency_s=overhead,
                       total_cost_usd=total((model_cost, router_cost)),
                       accounted_latency_s=total((model_latency, overhead)),
                       **independent)
            if policy == "hybrid":
                assert result["latency_s"] == row["accounted_latency_s"]
            rows.append(row)
            by_policy[policy] = row
            ledgers.append(dict(id=scenario["id"], policy=policy, calls=generate.log, result=result))
            router_ledgers.append(dict(id=scenario["id"], policy=policy, calls=router.log))
        pair = dict(id=scenario["id"], sha256=scenario["sha256"])
        for policy, row in by_policy.items():
            pair.update({f"{policy}_{key}": value for key, value in row.items()
                         if key not in ("id", "sha256", "policy", "synthetic_only")})
        pair["calls_avoided"] = by_policy["cascade"]["calls_count"] - by_policy["hybrid"]["calls_count"]
        for key in ("total_cost_usd", "model_latency_s", "accounted_latency_s"):
            a, b = by_policy["cascade"][key], by_policy["hybrid"][key]
            pair[f"hybrid_minus_cascade_{key}"] = None if a is None or b is None else b - a
        paired.append(pair)
    summaries = []
    for policy in POLICIES:
        selected = [row for row in rows if row["policy"] == policy]
        calls = [call for ledger in ledgers if ledger["policy"] == policy for call in ledger["calls"]]
        summary = dict(policy=policy, scenarios_count=len(selected), **ledger_totals(calls))
        for key in ("model_cost_usd", "model_latency_s", "router_cost_usd", "router_latency_s",
                    "total_cost_usd", "accounted_latency_s"):
            summary[key] = total(row[key] for row in selected)
        summaries.append(summary)
    return dict(synthetic_only=True, fixture=fixture, input_sha256=content_hash(fixture),
                rows=rows, paired=paired, policy_summaries=summaries,
                dispatch_ledgers=ledgers, router_ledgers=router_ledgers,
                calls_avoided=sum(pair["calls_avoided"] for pair in paired),
                limitation="Synthetic metadata, not billed prices or network wall-clock; no correctness claim; validation pending.")


def comparison_tables(payload):
    return (pd.DataFrame(payload["paired"], dtype=object),
            pd.DataFrame(payload["policy_summaries"], dtype=object))


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
