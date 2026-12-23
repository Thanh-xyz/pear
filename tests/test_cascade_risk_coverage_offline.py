"""Hand-counted selective-risk oracle and fail-closed comparison controls."""
from copy import deepcopy
import json

import pytest

from examples.cascade_risk_coverage_offline import build_inputs, compare_policies, run_example


def test_hand_counted_oracle_and_coverage_counterexample():
    result = run_example()
    loose2, loose3, strict = result["policy_summaries"]
    for summary in (loose2, loose3):
        assert summary["acceptance_coverage"] == dict(numerator=5, denominator=7, value=5/7)
        assert summary["observed_selective_risk"] == dict(numerator=1, denominator=3, value=1/3)
        assert summary["cheap_correctness_coverage"] == dict(numerator=3, denominator=5, value=3/5)
    assert strict["acceptance_coverage"] == dict(numerator=4, denominator=7, value=4/7)
    assert strict["observed_selective_risk"] == dict(numerator=0, denominator=2, value=0)
    assert strict["cheap_correctness_coverage"] == dict(numerator=2, denominator=4, value=.5)
    for summary in (loose2, loose3, strict):
        assert summary["correctness_coverage"] == dict(numerator=5, denominator=7, value=5/7)
        assert summary["correctness_unknown"] == summary["cheap_correctness_unknown"] == 2
        assert summary["missing_observation_count"] == summary["pro_fallback"] == 1
    assert [s["pro_consensus"] for s in (loose2, loose3, strict)] == [1, 1, 2]
    assert loose3["acceptance_coverage"]["value"] > strict["acceptance_coverage"]["value"]
    assert loose3["observed_selective_risk"]["value"] > strict["observed_selective_risk"]["value"]
    assert [s["calls_count"] for s in (loose2, loose3, strict)] == [24, 36, 42]
    # Full cascade: includes rejected local/flash batches, not just final tiers.
    for s, cost, latency in zip((loose2, loose3, strict), (.474, .711, 1.041), (42, 63, 81)):
        assert s["cost_usd"] == pytest.approx(cost)
        assert s["latency_s"] == latency
    assert all(not row["cheap_acceptance"] for row in result["rows"] if row["final_tier"] == "pro")
    assert result == run_example()
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("mutation", ["duplicate", "cohort", "scope", "split", "config",
                                     "orphan", "duplicate_observation", "stale_answer", "policy"])
def test_invalid_comparisons_fail_closed(mutation):
    policies = build_inputs()
    p = policies[0]
    if mutation == "duplicate":
        p["traces"].append(deepcopy(p["traces"][0]))
    elif mutation == "cohort":
        p["traces"].pop()
    elif mutation in ("scope", "split"):
        p["traces"][0][mutation] = "wrong"
    elif mutation == "config":
        p["correctness"][0]["k"] = 3
    elif mutation == "orphan":
        p["correctness"][0]["id"] = "outside"
    elif mutation == "duplicate_observation":
        p["correctness"].append(deepcopy(p["correctness"][0]))
    elif mutation == "stale_answer":
        p["correctness"][0]["final_answer"] = "stale"
    else:
        policies.append(deepcopy(p))
    with pytest.raises(ValueError):
        compare_policies(policies)


def test_unknown_not_wrong_empty_denominators_and_no_mutation():
    policies = build_inputs()
    for p in policies:
        p["correctness"] = []
    before = deepcopy(policies)
    out = compare_policies(policies)
    assert before == policies
    for s in out["policy_summaries"]:
        assert s["observed_selective_risk"] == dict(numerator=0, denominator=0, value=None)
        assert s["correctness_coverage"]["numerator"] == 0
        assert s["correctness_unknown"] == 7
    for p in policies:
        p["traces"] = []
    for s in compare_policies(policies)["policy_summaries"]:
        for field in ("acceptance_coverage", "observed_selective_risk",
                      "correctness_coverage", "cheap_correctness_coverage"):
            assert s[field] == dict(numerator=0, denominator=0, value=None)
        assert s["cost_usd"] is s["latency_s"] is None


def test_unknown_telemetry_preserves_subtotals_and_trace_validation():
    policies = build_inputs()
    step = policies[0]["traces"][0]["result"]["trace"][0]
    step["cost_usd"] = step["latency_s"] = None
    s = compare_policies(policies)["policy_summaries"][0]
    assert s["cost_usd"] is s["latency_s"] is None
    assert s["known_cost_usd"] == pytest.approx(.473)
    assert s["known_latency_s"] == 41
    assert s["unknown_cost_count"] == s["unknown_latency_count"] == 1
    policies[0]["traces"][0]["result"]["calls_count"] = 100
    with pytest.raises(ValueError, match="counters/path"):
        compare_policies(policies)
