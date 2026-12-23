"""Locked synthetic selective-risk comparison. No clients, tuning, or file IO."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import hashlib
import json

from eval.self_consistency_outcomes import analyze_self_consistency_outcomes
from src.routers.cascade import run_self_consistency_cascade


CONFIGS = ((2, 2), (3, 2), (3, 3))
SPLIT = "synthetic"


def _scope(k, min_votes):
    return f"synthetic-risk-v1/k{k}-v{min_votes}"


def _fraction(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "value": numerator / denominator if denominator else None}


def compare_policies(policies):
    """Fail closed on scope, duplicate identities, or unequal synthetic cohorts.

    Exactly the three predeclared configurations are compared, without ranking.
    Correctness remains a final-answer observation, never a consensus proxy.
    Missing observations are allowed; orphan observations are scope errors here.
    """
    configs, cohort, evaluated = set(), None, []
    for policy in policies:
        k, votes = policy["k"], policy["min_votes"]
        if type(k) is not int or type(votes) is not int:
            raise ValueError("policy config must use integers")
        config = (k, votes)
        if config not in CONFIGS or config in configs:
            raise ValueError("duplicate or unlocked policy")
        configs.add(config)
        traces, observations = policy["traces"], policy["correctness"]
        for record in [*traces, *observations]:
            if (record.get("scope") != _scope(k, votes) or record.get("split") != SPLIT
                    or record.get("k") != k or record.get("min_votes") != votes):
                raise ValueError("record outside policy scope/config/split")
            if not isinstance(record.get("id"), str) or not record["id"].strip():
                raise ValueError("id must be a nonempty string")
        ids = [r["id"] for r in traces]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate trace ID")
        if cohort is not None and set(ids) != cohort:
            raise ValueError("policies must have the same ID cohort")
        cohort = set(ids)
        if any(r["id"] not in cohort for r in observations):
            raise ValueError("correctness ID outside trace cohort")
        evaluated.append((config, analyze_self_consistency_outcomes(traces, observations)))
    if configs != set(CONFIGS):
        raise ValueError("all three locked policies are required")

    summaries, all_rows = [], []
    for (k, votes), result in evaluated:
        rows = deepcopy(result["rows"])
        for row in rows:
            row["cheap_acceptance"] = (row["final_tier"] in ("local", "flash")
                                       and row["accepted_by_consensus"])
        cheap = [r for r in rows if r["cheap_acceptance"]]
        known_cheap = sum(r["correctness"] is not None for r in cheap)
        known = sum(r["correctness"] is not None for r in rows)
        summary = {
            "k": k, "min_votes": votes,
            "acceptance_coverage": _fraction(len(cheap), len(rows)),
            "observed_selective_risk": _fraction(
                sum(r["correctness"] is False for r in cheap), known_cheap),
            "cheap_correctness_coverage": _fraction(known_cheap, len(cheap)),
            "correctness_coverage": _fraction(known, len(rows)),
            "cheap_correctness_unknown": len(cheap) - known_cheap,
            "correctness_unknown": len(rows) - known,
            "pro_fallback": sum(r["pro_fallback"] for r in rows),
            "pro_consensus": sum(r["final_tier"] == "pro" and r["accepted_by_consensus"]
                                 for r in rows),
            "calls_count": sum(r["calls_count"] for r in rows),
            "missing_observation_count": len(result["unmatched_traces"]),
        }
        for key in ("cost_usd", "known_cost_usd", "unknown_cost_count", "latency_s",
                    "known_latency_s", "unknown_latency_count"):
            summary[key] = result["summary"][key]
        summaries.append(summary)
        all_rows.extend(rows)
    return {"policy_summaries": summaries, "rows": all_rows}


def fixed_fixture():
    """Ordered prefix schedules and independent adjudications locked together.

    Adjudications specify exact expected final answers/tiers, not vote quality.
    None is explicit unknown; 'missing' means no observation was recorded.
    """
    stable, unique = ["right"] * 3, ["a", "b", "c"]
    return {
        "version": "synthetic-selective-risk-v1", "configs": CONFIGS,
        "metadata": {"local": {"cost_usd": .001, "latency_s": 1},
                     "flash": {"cost_usd": .01, "latency_s": 2},
                     "pro": {"cost_usd": .1, "latency_s": 4}},
        "schedules": {
            "001": dict(local=stable, flash=stable, pro=stable),
            "002": dict(local=["wrong", "wrong", "other"], flash=unique, pro=stable),
            "003": dict(local=unique, flash=stable, pro=stable),
            "004": dict(local=unique, flash=unique, pro=["p", "q", "r"]),
            "005": dict(local=["unknown"] * 3, flash=stable, pro=stable),
            "006": dict(local=unique, flash=unique, pro=stable),
            "007": dict(local=["unobserved"] * 3, flash=stable, pro=stable),
        },
        "observations": {
            "001": [["right", "local", True]] * 3,
            "002": [["wrong", "local", False], ["wrong", "local", False],
                    ["right", "pro", True]],
            "003": [["right", "flash", True]] * 3,
            "004": [["q", "pro", True], ["r", "pro", False], ["r", "pro", False]],
            "005": [["unknown", "local", None]] * 3,
            "006": [["right", "pro", True]] * 3,
            "007": "missing",
        },
    }


def build_inputs(fixture=None):
    fixture = fixed_fixture() if fixture is None else fixture
    policies = []
    for policy_index, (k, votes) in enumerate(fixture["configs"]):
        traces, observations = [], []
        for ident, schedule in fixture["schedules"].items():
            counts = Counter()

            def generate(*, tier, prompt, temperature):
                index = counts[tier]
                counts[tier] += 1
                return schedule[tier][index], dict(fixture["metadata"][tier])

            result = run_self_consistency_cascade(generate, "synthetic", k=k, min_votes=votes)
            key = dict(scope=_scope(k, votes), id=ident, split=SPLIT, k=k, min_votes=votes)
            traces.append({**key, "result": result})
            adjudication = fixture["observations"][ident]
            if adjudication != "missing":
                answer, tier, correct = adjudication[policy_index]
                observations.append({**key, "observation": "final_answer", "final_answer": answer,
                                     "final_tier": tier, "correctness": correct})
        policies.append(dict(k=k, min_votes=votes, traces=traces, correctness=observations))
    return policies


def run_example():
    fixture = fixed_fixture()
    encoded = json.dumps(fixture, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return {"data_kind": "synthetic", "fixture_version": fixture["version"],
            "input_sha256": hashlib.sha256(encoded.encode()).hexdigest(),
            "cost_basis": "synthetic_metadata_not_billing",
            "latency_basis": "sum_of_all_invoked_calls_not_wall_clock",
            "limitation": "Fixed illustrative policies only; no tuning, winner, held-out inference, "
                          "or deployment change. Observed risk excludes unknown correctness.",
            **compare_policies(build_inputs(fixture))}


if __name__ == "__main__":
    print(json.dumps(run_example(), indent=2, allow_nan=False))
