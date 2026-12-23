"""Offline producer/consumer parity, using unmodified real cascade outputs."""
from copy import deepcopy
import json

import numpy as np
import pytest

from eval.self_consistency_diagnostics import analyze_self_consistency_trace, self_consistency_tier_table
from eval.self_consistency_outcomes import analyze_self_consistency_outcomes
from src.routers.cascade import run_self_consistency_cascade


def produce(responses, errors=(), unknown=(), **options):
    calls = []

    def generate(**kwargs):
        index = len(calls)
        calls.append(kwargs)
        meta = {} if index in unknown else {"latency_s": .5, "cost_usd": .125}
        if index in errors:
            meta["extra"] = {"error": "synthetic transport failure"}
        return responses[index], meta

    return run_self_consistency_cascade(generate, "synthetic", **options), calls


@pytest.mark.parametrize("responses,errors,answer,tier,reason,votes", [
    (["42", "42", None, "7", "7", None], (0, 1), "7", "flash", "consensus", 0),
    (["42", "42", None, "a", "b", "c", "d", "e", "f"], (1,), "f", "pro", "pro_fallback", 1),
    (list("abcdefghi"), (8,), "h", "pro", "pro_fallback", 3),
    (list("abcdef") + ["42"] * 3, (6, 7, 8), None, "pro", "pro_fallback", 3),
    (list("abcdef") + ["42", "42", "42"], (7, 8), "42", "pro", "pro_fallback", 3),
    (list("abcdef") + ["7", "7", "7"], (8,), "7", "pro", "consensus", 3),
    (list("abcdefg") + ["", "error"], (8,), None, "pro", "pro_fallback", 3),
])
def test_real_trace_error_parity(responses, errors, answer, tier, reason, votes):
    result, calls = produce(responses, errors)
    before = deepcopy(result)
    diag = analyze_self_consistency_trace(result)
    assert result["answer"] == diag["answer"] == answer
    assert result["final_tier"] == diag["final_tier"] == tier
    assert diag["acceptance_reason"] == reason
    assert diag["rows"][0]["nonempty_votes"] == votes
    assert diag["min_votes"] == 2
    assert diag["calls_count"] == len(calls) == len(responses)
    assert diag["latency_s"] == result["latency_s"] == .5 * len(calls)
    assert diag["cost_usd"] == result["cost_usd"] == .125 * len(calls)
    for index, row in enumerate(diag["rows"], 1):
        assert row["calls_count"] == 3
        assert row["cumulative_calls_count"] == 3 * index
        assert row["latency_s"] == 1.5
        assert row["cost_usd"] == .375
        assert row["cumulative_latency_s"] == 1.5 * index
        assert row["cumulative_cost_usd"] == .375 * index
    assert self_consistency_tier_table(result).to_dict("records") == diag["rows"]
    json.dumps(diag, allow_nan=False)
    assert result == before


def test_error_unknown_telemetry_remains_unknown():
    result, _ = produce(["42", "42", None, "7", "7", None], (0, 1), (0,))
    diag = analyze_self_consistency_trace(result)
    assert diag["calls_count"] == 6
    assert diag["latency_s"] is diag["cost_usd"] is None
    assert diag["known_latency_s"] == 2.5
    assert diag["known_cost_usd"] == .625
    assert diag["unknown_latency_count"] == diag["unknown_cost_count"] == 1
    assert diag["rows"][-1]["cumulative_known_latency_s"] == 2.5
    assert diag["rows"][-1]["cumulative_unknown_cost_count"] == 1
    json.dumps(diag, allow_nan=False)


def test_custom_threshold_not_lowered_by_errors():
    result, _ = produce(["42"] * 4 + list("abcd") + list("efgh"), (0, 1), k=4, min_votes=3)
    diag = analyze_self_consistency_trace(result, k=4, min_votes=3)
    assert diag["rows"][0]["max_votes"] == 2
    assert not diag["rows"][0]["min_votes_met"]
    assert diag["calls_count"] == 12
    assert diag["min_votes"] == 3


@pytest.mark.parametrize("marker", [None, 0, 1, "true", "false", [], {}, np.bool_(True), np.bool_(False)])
def test_marker_type_is_strict_and_never_coerced(marker):
    result, _ = produce(["42", "42", "7"])
    result["trace"][0]["response_error"] = marker
    before = deepcopy(result)
    for analyze in (analyze_self_consistency_trace, self_consistency_tier_table):
        with pytest.raises(ValueError, match="response_error.*bool"):
            analyze(result)
        assert result == before


def test_legacy_absent_marker_and_explicit_false_are_equivalent():
    result, _ = produce(["42", "42", "7"])
    assert all("response_error" not in step for step in result["trace"])
    legacy = analyze_self_consistency_trace(result)
    for step in result["trace"]:
        step["response_error"] = False
    before = deepcopy(result)
    assert analyze_self_consistency_trace(result) == legacy
    assert result == before
    json.dumps(legacy, allow_nan=False)


@pytest.mark.parametrize("all_errors", [False, True])
def test_legacy_pro_fallback_unchanged(all_errors):
    # No marker: evaluator retains historical last-response fallback semantics.
    result, _ = produce(list("abcdefghi"))
    if all_errors:
        # Historical traces do not carry enough information to infer errors.
        result["trace"][-1]["response"] = "historical error text"
        result["answer"] = "historicalerrortext"
    diag = analyze_self_consistency_trace(result)
    assert diag["answer"] == result["answer"]
    assert diag["acceptance_reason"] == "pro_fallback"


@pytest.mark.parametrize("responses,errors,answer,tier,correct", [
    (["42", "42", None, "7", "7", None], (0, 1), "7", "flash", False),
    (list("abcdefghi"), (8,), "h", "pro", True),
    (list("abcdef") + ["42"] * 3, (6, 7, 8), None, "pro", None),
])
def test_outcomes_join_independent_final_answer_observation(responses, errors, answer, tier, correct):
    result, _ = produce(responses, errors)
    key = dict(scope="AP473-synthetic", id="001", split="synthetic", k=3, min_votes=2)
    traces = [{**key, "result": result}]
    observations = [{**key, "observation": "final_answer", "final_answer": answer,
                     "final_tier": tier, "correctness": correct}]
    before = deepcopy((traces, observations))
    out = analyze_self_consistency_outcomes(traces, observations)
    assert out["rows"][0]["final_answer"] == answer
    assert out["rows"][0]["correctness"] is correct
    assert out["rows"][0]["calls_count"] == len(responses)
    assert out["summary"]["correctness_unknown"] == int(correct is None)
    assert out["summary"]["consensus_wrong"] == int(tier == "flash")
    assert out["summary"]["latency_s"] == .5 * len(responses)
    assert out["summary"]["cost_usd"] == .125 * len(responses)
    json.dumps(out, allow_nan=False)
    assert (traces, observations) == before
    observations[0]["final_answer"] = "stale"
    with pytest.raises(ValueError, match="conflicts"):
        analyze_self_consistency_outcomes(traces, observations)
