"""Fixed synthetic schedules and independently specified final observations."""
from copy import deepcopy
import json

import pytest

from eval.self_consistency_outcomes import analyze_self_consistency_outcomes
from src.routers.cascade import run_self_consistency_cascade


def synthetic_fixture():
    schedules = [
        ("001", ["wrong"] * 3, False),
        ("002", ["a", "b", "c", "right", "right", "other"], True),
        ("003", list("abcdefghi"), False),
        ("004", ["unknown"] * 3, None),
        ("005", ["unmatched"] * 3, None),
    ]
    traces, observations = [], []
    for ident, responses, correct in schedules:
        stream = iter(responses)
        result = run_self_consistency_cascade(
            lambda **kwargs: (next(stream), {"latency_s": .5, "cost_usd": .01}), "synthetic",
        )
        key = dict(scope="synthetic-run-v1", id=ident, split="synthetic", k=3, min_votes=2)
        traces.append({**key, "result": result})
        if ident != "005":
            observations.append({**key, "observation": "final_answer", "final_answer": result["answer"],
                                 "final_tier": result["final_tier"], "correctness": correct})
    observations.append({**observations[0], "id": "orphan"})
    return traces, observations


def test_reference_counts_and_denominators():
    traces, observations = synthetic_fixture()
    before = deepcopy((traces, observations))
    out = analyze_self_consistency_outcomes(traces, observations)
    assert (traces, observations) == before
    s = out["summary"]
    assert {name: s[name] for name in (
        "n_traces", "matched_correctness", "accepted_by_consensus", "pro_fallback",
        "correctness_true", "correctness_false", "correctness_unknown", "accuracy_denominator",
        "consensus_wrong", "consensus_correctness_denominator",
    )} == dict(n_traces=5, matched_correctness=4, accepted_by_consensus=4, pro_fallback=1,
              correctness_true=1, correctness_false=2, correctness_unknown=2, accuracy_denominator=3,
              consensus_wrong=1, consensus_correctness_denominator=2)
    assert s["observed_final_accuracy"] == pytest.approx(1 / 3)
    assert s["consensus_wrong_rate"] == .5
    assert s["latency_s"] == 12 and s["cost_usd"] == pytest.approx(.24)
    assert [r["id"] for r in out["unmatched_traces"]] == ["005"]
    assert [r["id"] for r in out["unmatched_correctness"]] == ["orphan"]
    groups = {r["final_tier"]: r for r in out["by_scope_final_tier"]}
    assert groups["local"]["correctness_false"] == 1
    assert groups["local"]["correctness_unknown"] == 2
    assert groups["local"]["accuracy_denominator"] == 1
    assert groups["flash"]["correctness_true"] == 1
    assert groups["flash"]["latency_s"] == 3  # Includes prior local calls.
    assert groups["pro"]["pro_fallback"] == 1
    assert groups["pro"]["consensus_wrong_rate"] is None
    json.dumps(out, allow_nan=False)


@pytest.mark.parametrize("side", [0, 1])
def test_duplicate_keys_rejected(side):
    inputs = list(synthetic_fixture())
    inputs[side].append(deepcopy(inputs[side][0]))
    with pytest.raises(ValueError, match="duplicate"):
        analyze_self_consistency_outcomes(*inputs)


@pytest.mark.parametrize("field,value", [("split", "val"), ("k", 4), ("min_votes", 3)])
def test_conflicting_scopes_rejected(field, value):
    traces, obs = synthetic_fixture()
    obs[0][field] = value
    with pytest.raises(ValueError, match="conflicting scope"):
        analyze_self_consistency_outcomes(traces, obs)


@pytest.mark.parametrize("field,value", [("id", 1), ("id", ""), ("scope", None), ("split", " "),
                                         ("k", True), ("k", 0), ("min_votes", 2.0), ("min_votes", 4)])
@pytest.mark.parametrize("side", [0, 1])
def test_bad_join_keys(field, value, side):
    inputs = synthetic_fixture()
    inputs[side][0][field] = value
    with pytest.raises(ValueError):
        analyze_self_consistency_outcomes(*inputs)


@pytest.mark.parametrize("field,value", [("correctness", 1), ("correctness", "false"),
                                         ("observation", "vote"), ("final_answer", 7),
                                         ("final_answer", "stale"), ("final_tier", "flash")])
def test_reject_invalid_or_stale_observations(field, value):
    traces, obs = synthetic_fixture()
    obs[0][field] = value
    with pytest.raises(ValueError):
        analyze_self_consistency_outcomes(traces, obs)


@pytest.mark.parametrize("field", ["correctness", "final_answer", "observation", "final_tier"])
def test_missing_observation_field(field):
    traces, obs = synthetic_fixture()
    del obs[0][field]
    with pytest.raises(ValueError):
        analyze_self_consistency_outcomes(traces, obs)


def test_invalid_trace_rejected_even_without_correctness():
    traces, obs = synthetic_fixture()
    traces[-1]["result"]["calls_count"] = 99
    with pytest.raises(ValueError, match="counters/path"):
        analyze_self_consistency_outcomes(traces, obs)


def test_empty_unknown_and_scope_isolation():
    empty = analyze_self_consistency_outcomes([], [])
    assert empty["summary"]["observed_final_accuracy"] is None
    assert empty["summary"]["latency_s"] is None
    assert empty["by_scope_final_tier"] == []
    traces, obs = synthetic_fixture()
    # Same ID in an independently named run is never joined accidentally.
    obs[0]["scope"] = "different-run"
    out = analyze_self_consistency_outcomes(traces, obs)
    assert out["rows"][0]["correctness"] is None
    assert len(out["unmatched_traces"]) == len(out["unmatched_correctness"]) == 2
    out = analyze_self_consistency_outcomes(traces, [])
    assert out["summary"]["correctness_unknown"] == 5
    assert out["summary"]["consensus_wrong_rate"] is None


def test_unknown_telemetry_and_aggregate_overflow():
    traces, obs = synthetic_fixture()
    traces[0]["result"]["trace"][0]["latency_s"] = None
    out = analyze_self_consistency_outcomes(traces, obs)
    assert out["summary"]["latency_s"] is None
    assert out["summary"]["known_latency_s"] == 11.5
    assert out["summary"]["unknown_latency_count"] == 1
    for envelope in traces:
        for step in envelope["result"]["trace"]:
            step["latency_s"] = 1e307
    with pytest.raises(ValueError, match="latency_s"):
        analyze_self_consistency_outcomes(traces, obs)


def test_multiple_scopes_and_custom_config():
    traces, obs = synthetic_fixture()
    stream = iter(["x", "x"])
    result = run_self_consistency_cascade(lambda **kw: (next(stream), {}), "synthetic", k=2, min_votes=2)
    key = dict(scope="custom-run", id="001", split="synthetic", k=2, min_votes=2)
    traces.append({**key, "result": result})
    obs.append({**key, "observation": "final_answer", "final_answer": result["answer"],
                "final_tier": "local", "correctness": True})
    out = analyze_self_consistency_outcomes(traces, obs)
    assert len(out["by_scope_final_tier"]) == 4
    assert out["summary"]["accuracy_denominator"] == 4
    assert out["summary"]["correctness_true"] == 2
