"""Paired runtime-only local contribution demo; no client or network.

Run: .venv/bin/python -m examples.cascade_local_contribution_offline
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import hashlib
import json
import math
from unittest.mock import patch

import pandas as pd

from src.routers import cascade


TIERS = ("local", "flash", "pro")
CONFIGS = {"three_tier": TIERS, "two_tier": ("flash", "pro")}
LIMITATION = (
    "Synthetic fixed responses and synthetic per-call USD/seconds only; not measured "
    "billing or wall-clock latency and not evidence of real local contribution. "
    "Consensus is not correctness. No fitting, threshold selection or real policy changes. "
    "The offline TIERS override is scoped and restored; run serially, not concurrently."
)


def fixed_fixture() -> dict:
    """Gold is independently hand-declared, never derived from consensus."""
    scenarios = [
        dict(id="local_correct", question="2 + 2", gold="4",
             responses=dict(local=["4", "4", "5"], flash=["4", "4", "6"], pro=["4"] * 3)),
        dict(id="local_wrong", question="3 + 3", gold="6",
             responses=dict(local=["7", "7", "6"], flash=["6", "6", "7"], pro=["6"] * 3)),
        dict(id="local_disagrees_flash", question="4 + 4", gold="8",
             responses=dict(local=["1", "2", "3"], flash=["8", "8", "9"], pro=["8"] * 3)),
        dict(id="local_disagrees_pro", question="5 + 5", gold="10",
             responses=dict(local=["1", "2", "3"], flash=["4", "5", "6"], pro=["10", "10", "11"])),
        dict(id="unknown_telemetry", question="6 + 6", gold="12",
             responses=dict(local=["1", "2", "3"], flash=["12", "12", "13"], pro=["12"] * 3)),
    ]
    for scenario in scenarios:
        responses = scenario.pop("responses")
        scenario["schedule"] = {
            tier: [dict(response=response, meta=dict(cost_usd=cost, latency_s=latency))
                   for response in responses[tier]]
            for tier, cost, latency in (("local", .001, 1.), ("flash", .01, 2.), ("pro", .1, 4.))
        }
    # Same missing Flash entry is consumed in both arms; one local entry also absent.
    scenarios[-1]["schedule"]["flash"][1]["meta"] = {}
    scenarios[-1]["schedule"]["local"][0]["meta"] = {}
    return dict(version="synthetic-local-contribution-v1", configs=CONFIGS,
                parameters=dict(k=3, min_votes=2, temperature=.7), scenarios=scenarios)


class LockedSchedule:
    """Independent per-question/tier/vote addresses; never a shared queue."""

    def __init__(self, scenario: dict, tiers: tuple):
        self.scenario = deepcopy(scenario)
        self.tiers = tiers
        self.counts = Counter()
        self.ledger = []

    def __call__(self, *, tier, prompt, temperature):
        assert tier in self.tiers
        assert prompt == self.scenario["question"] and temperature == .7
        vote = self.counts[tier]
        entry = deepcopy(self.scenario["schedule"][tier][vote])
        self.counts[tier] += 1
        self.ledger.append(dict(id=self.scenario["id"], tier=tier, vote=vote, **entry))
        return entry["response"], entry["meta"]


def totals(calls: list[dict]) -> dict:
    """Independently reduce ledger OR normalized runtime trace; unknown != zero."""
    out = dict(calls_count=len(calls),
               calls_by_tier={tier: sum(c["tier"] == tier for c in calls) for tier in TIERS})
    for field, known_field, missing_field in (
        ("cost_usd", "known_cost_usd", "unknown_cost_count"),
        ("latency_s", "known_latency_s", "unknown_latency_count"),
    ):
        values = [c.get("meta", c).get(field) for c in calls]
        known = [v for v in values if isinstance(v, (int, float))
                 and not isinstance(v, bool) and math.isfinite(v) and v >= 0]
        out[missing_field] = len(values) - len(known)
        out[known_field] = sum(known) if known else None
        out[field] = out[known_field] if out[missing_field] == 0 else None
    return out


def comparison_tables(payload: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    return pd.DataFrame(payload["rows"], dtype=object), pd.DataFrame(payload["paired"], dtype=object)


def run_example() -> dict:
    fixture = fixed_fixture()
    encoded = json.dumps(fixture, sort_keys=True, separators=(",", ":"), allow_nan=False)
    rows, paired, runs = [], [], []
    for scenario in fixture["scenarios"]:
        arms = {}
        for config, tiers in CONFIGS.items():
            generate = LockedSchedule(scenario, tiers)
            # Production currently exposes TIERS as a module constant, not a keyword.
            # Only the offline harness overrides it; the actual algorithm is reused.
            with patch.object(cascade, "TIERS", tiers):
                result = cascade.run_self_consistency_cascade(
                    generate, scenario["question"], **fixture["parameters"])
            independent = totals(generate.ledger)
            assert totals(result["trace"]) == independent
            for field in ("calls_count", "cost_usd", "latency_s", "known_latency_s", "unknown_latency_count"):
                assert result[field] == independent[field], field
            assert result["tiers_invoked"] == [c["tier"] for c in generate.ledger]
            row = dict(id=scenario["id"], config=config, final_tier=result["final_tier"],
                       answer=result["answer"], synthetic_gold=scenario["gold"],
                       correct=result["answer"] == scenario["gold"], **independent)
            rows.append(row)
            arms[config] = row
            runs.append(dict(id=scenario["id"], config=config, trace=result["trace"], ledger=generate.ledger))
        pair = dict(id=scenario["id"])
        for field in ("final_tier", "correct", "calls_by_tier", "calls_count", "cost_usd", "latency_s"):
            a, b = (arms[name][field] for name in CONFIGS)
            pair[f"three_tier_{field}"], pair[f"two_tier_{field}"] = a, b
            if field in ("calls_count", "cost_usd", "latency_s"):
                pair[f"delta_two_minus_three_{field}"] = None if a is None or b is None else b - a
        paired.append(pair)
    summaries = [dict(config=config, scenarios_count=len(fixture["scenarios"]),
                      **totals([c for run in runs if run["config"] == config for c in run["ledger"]]))
                 for config in CONFIGS]
    return dict(data_kind="synthetic", fixture=fixture,
                fixture_sha256=hashlib.sha256(encoded.encode()).hexdigest(), limitation=LIMITATION,
                rows=rows, paired=paired, runs=runs, summaries=summaries)


if __name__ == "__main__":
    print(json.dumps(run_example(), indent=2, allow_nan=False))
