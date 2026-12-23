"""Deterministic budget matrix; no client, keys, network, or gold labels.

Run from the repository root: python -m examples.self_consistency_budget_offline
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json

from eval.self_consistency_diagnostics import LIMITATION, analyze_self_consistency_trace
from src.routers.cascade import TIERS, run_self_consistency_cascade


CONFIGS = ((2, 2), (3, 2), (3, 3))


def fixed_fixture() -> dict:
    """Fresh fixture on each run; tier-index prefixes are shared across configs."""
    stable = ["42", "42", "42"]
    unique = ["1", "2", "3"]
    return {
        "fixture_version": "synthetic-budget-v1",
        "sampling": "fixed ordered responses; no RNG or seed required",
        "temperature": 0.7,
        "configs": [list(config) for config in CONFIGS],
        "metadata_by_tier": {
            "local": {"cost_usd": .001, "latency_s": 1},
            "flash": {"cost_usd": .01, "latency_s": 2},
            "pro": {"cost_usd": .1, "latency_s": 4},
        },
        "scenarios": [
            {"id": "local_consensus", "responses": dict(local=stable, flash=stable, pro=stable)},
            {"id": "flash_consensus", "responses": dict(local=unique, flash=stable, pro=stable)},
            {"id": "pro_fallback", "responses": dict(local=unique, flash=unique, pro=unique)},
            {"id": "empty_votes_partial_metadata",
             "responses": dict(local=["", " ", "1"], flash=stable, pro=stable),
             "missing_measurement": {"tier": "flash", "index": 0}},
            {"id": "threshold_sensitive",
             "responses": dict(local=["11", "11", "12"], flash=stable, pro=stable)},
        ],
    }


def _summarize(rows: list[dict], k: int, min_votes: int) -> dict:
    summary = {"k": k, "min_votes": min_votes, "scenario_count": len(rows),
               "calls_by_tier": {tier: sum(r["calls_by_tier"][tier] for r in rows) for tier in TIERS},
               "calls_count": sum(r["calls_count"] for r in rows)}
    for total, known, unknown in (("cost_usd", "known_cost_usd", "unknown_cost_count"),
                                  ("latency_s", "known_latency_s", "unknown_latency_count")):
        known_values = [r[known] for r in rows if r[known] is not None]
        summary[known] = sum(known_values) if known_values else None
        summary[unknown] = sum(r[unknown] for r in rows)
        summary[total] = summary[known] if summary[unknown] == 0 else None
    return summary


def run_example() -> dict:
    """Execute the real cascade with fresh synthetic generators for every cell.

    The hash binds configurations, ordered outputs, missing measurements and
    synthetic metadata, not just scenario names. Nothing is written to disk.
    """
    fixture = fixed_fixture()
    encoded = json.dumps(fixture, sort_keys=True, separators=(",", ":"), allow_nan=False)
    rows, summaries = [], []
    for k, min_votes in fixture["configs"]:
        config_rows = []
        for scenario in fixture["scenarios"]:
            counts = Counter()

            def generate(*, tier, prompt, temperature):
                assert prompt == "synthetic budget scenario: " + scenario["id"]
                assert temperature == fixture["temperature"]
                index = counts[tier]
                counts[tier] += 1
                metadata = dict(fixture["metadata_by_tier"][tier])
                if scenario.get("missing_measurement") == {"tier": tier, "index": index}:
                    metadata = {}
                return scenario["responses"][tier][index], metadata

            result = run_self_consistency_cascade(
                generate, "synthetic budget scenario: " + scenario["id"],
                k=k, min_votes=min_votes, temperature=fixture["temperature"],
            )
            diag = analyze_self_consistency_trace(result, k=k, min_votes=min_votes)
            row = {key: diag[key] for key in (
                "k", "min_votes", "final_tier", "calls_count", "acceptance_reason", "answer",
                "cost_usd", "known_cost_usd", "unknown_cost_count",
                "latency_s", "known_latency_s", "unknown_latency_count",
            )}
            row.update(scenario_id=scenario["id"], data_kind="synthetic",
                       calls_by_tier={tier: counts[tier] for tier in TIERS})
            config_rows.append(row)
        rows.extend(config_rows)
        summaries.append(_summarize(config_rows, k, min_votes))
    return {"data_kind": "synthetic", "fixture_version": fixture["fixture_version"],
            "fixture_description": fixture["sampling"],
            "input_sha256": hashlib.sha256(encoded.encode("utf-8")).hexdigest(),
            "limitation": LIMITATION, "rows": rows, "config_summaries": summaries}


if __name__ == "__main__":
    print(json.dumps(run_example(), indent=2, allow_nan=False))
