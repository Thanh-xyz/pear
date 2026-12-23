"""Synthetic generators exercise actual cascade outputs, without model APIs."""
from copy import deepcopy
import json
import math

import pytest

from eval.self_consistency_diagnostics import analyze_self_consistency_trace, self_consistency_tier_table
from src.routers.cascade import _answer, run_self_consistency_cascade


def run(responses, metadata=None, **kwargs):
    outputs = iter(responses)
    calls = []

    def generate(**kw):
        calls.append(kw)
        meta = metadata[len(calls) - 1] if metadata is not None else {"latency_s": .5, "cost_usd": .01}
        return next(outputs), meta

    result = run_self_consistency_cascade(generate, "synthetic q", **kwargs)
    return result, calls


@pytest.mark.parametrize("responses,tier,reason", [
    (["42", "42", "7"], "local", "consensus"),
    (["1", "2", "3", "42", "7", "42"], "flash", "consensus"),
    ([str(i) for i in range(9)], "pro", "pro_fallback"),
    (["1", "2", "3", "4", "5", "6", "42", "42", "7"], "pro", "consensus"),
    (["", " ", ""] * 3, "pro", "pro_fallback"),
    (["", "", "1", "2", "2", ""], "flash", "consensus"),
])
def test_paths(responses, tier, reason):
    result, calls = run(responses)
    before = deepcopy(result)
    diag = analyze_self_consistency_trace(result)
    assert result == before
    assert diag["calls_count"] == len(calls) == len(responses)
    assert diag["final_tier"] == tier and diag["acceptance_reason"] == reason
    assert diag["answer"] == result["answer"]
    for i, row in enumerate(diag["rows"]):
        batch = responses[i * 3:i * 3 + 3]
        assert row["calls_count"] == 3
        assert row["nonempty_votes"] == sum(_answer(r) is not None for r in batch)
        assert row["cumulative_calls_count"] == 3 * (i + 1)
        assert row["cumulative_latency_s"] == 1.5 * (i + 1)
        assert row["cumulative_cost_usd"] == pytest.approx(.03 * (i + 1))
        assert row["final_tier"] == tier
    last = diag["rows"][-1]
    assert last["accepted_by_consensus"] == (reason == "consensus")
    assert last["pro_fallback"] == (reason == "pro_fallback")
    assert "accuracy" not in diag and "correct" not in diag
    json.dumps(diag, allow_nan=False)


def test_shared_normalization_and_table():
    result, _ = run([" 42 ", "42", "7"])
    diag = analyze_self_consistency_trace(result)
    assert diag["rows"][0]["vote_groups"] == {_answer("42"): 2, _answer("7"): 1}
    assert self_consistency_tier_table(result).to_dict("records") == diag["rows"]


@pytest.mark.parametrize("bad", [None, {}, {"latency_s": -1, "cost_usd": float("nan")},
                                  {"latency_s": True, "cost_usd": "1"}])
def test_partial_unknown_metadata(bad):
    result, _ = run(["1", "2", "3", "42", "42", "7"],
                    [dict(latency_s=0, cost_usd=0), bad] + [dict(latency_s=.5, cost_usd=.01)] * 4)
    diag = analyze_self_consistency_trace(result)
    assert diag["latency_s"] is diag["cost_usd"] is None
    assert diag["known_latency_s"] == 2
    assert diag["known_cost_usd"] == .04
    assert diag["unknown_latency_count"] == diag["unknown_cost_count"] == 1
    last = diag["rows"][-1]
    assert last["latency_s"] == 1.5  # Flash itself is fully observed.
    assert last["cumulative_latency_s"] is last["cumulative_cost_usd"] is None
    assert last["cumulative_unknown_latency_count"] == 1
    assert self_consistency_tier_table(result).iloc[-1]["cumulative_latency_s"] is None


@pytest.mark.parametrize("meta,total,unknown", [(None, None, 3), ({}, None, 3),
                                                ({"latency_s": 0, "cost_usd": 0}, 0, 0)])
def test_missing_and_observed_zero(meta, total, unknown):
    result, _ = run(["42", "42", "7"], [meta] * 3)
    diag = analyze_self_consistency_trace(result)
    assert diag["latency_s"] == diag["cost_usd"] == total
    assert diag["known_latency_s"] == diag["known_cost_usd"] == total
    assert diag["unknown_latency_count"] == diag["unknown_cost_count"] == unknown


def test_custom_threshold_and_first_seen_tie():
    result, _ = run(["a", "b", "b", "a"], k=4, min_votes=2)
    diag = analyze_self_consistency_trace(result, k=4, min_votes=2)
    assert diag["answer"] == _answer("a")
    assert diag["rows"][0]["vote_groups"] == {_answer("a"): 2, _answer("b"): 2}


@pytest.mark.parametrize("field", ["latency_s", "cost_usd"])
@pytest.mark.parametrize("scope", ["tier", "cumulative"])
@pytest.mark.parametrize("missing", [False, True])
def test_reject_finite_metadata_aggregate_overflow(field, scope, missing):
    if scope == "tier":
        responses = ["42", "42", "7"]
        values = [1e308, 1e308, None if missing else 0.0]
    else:
        responses = ["1", "2", "3", "42", "42", "7"]
        # Each tier total is finite; only the cross-tier total overflows.
        values = [1e308, 0.0, None if missing else 0.0, 1e308, 0.0, 0.0]
    metadata = [{field: value} if value is not None else {} for value in values]
    assert all(math.isfinite(meta[field]) for meta in metadata if field in meta)
    # The production aggregator rejects overflowing complete totals (and known
    # latency subtotals) before a result can reach diagnostics. Keep that guard
    # covered without depending on it to manufacture an invalid diagnostic input.
    if field == "latency_s" or not missing:
        with pytest.raises(ValueError, match=field):
            run(responses, metadata)
    else:
        partial_result, _ = run(responses, metadata)
        assert partial_result["cost_usd"] is None

    # Build a valid production path with safe telemetry, then inject finite
    # per-call values into its trace. This deliberately malformed external trace
    # independently exercises both diagnostic entry points, including partial
    # cost subtotals which production correctly reports as unknown totals.
    result, _ = run(responses, [{field: 0.0} for _ in responses])
    for step, meta in zip(result["trace"], metadata):
        step[field] = meta.get(field)
    before = deepcopy(result)
    for analyze in (analyze_self_consistency_trace, self_consistency_tier_table):
        with pytest.raises(ValueError, match=field):
            analyze(result)
        assert result == before


@pytest.mark.parametrize("value", [0.0, 2e307, None])
def test_large_finite_and_nullable_telemetry_remain_json_safe(value):
    metadata = [{"latency_s": value, "cost_usd": value}] * 6
    result, _ = run(["1", "2", "3", "42", "42", "7"], metadata)
    before = deepcopy(result)
    diag = analyze_self_consistency_trace(result)
    for field in ("latency_s", "cost_usd"):
        expected = None if value is None else pytest.approx(value * 6)
        assert diag[field] == expected
        assert diag[f"known_{field}"] == expected
        assert diag["rows"][-1][f"cumulative_{field}"] == expected
    json.dumps(diag, allow_nan=False)
    json.dumps(self_consistency_tier_table(result).to_dict("records"), allow_nan=False)
    assert result == before


@pytest.mark.parametrize("kwargs", [{"k": True}, {"k": 0}, {"min_votes": 0},
                                    {"min_votes": 4}, {"min_votes": 2.0}])
def test_invalid_parameters(kwargs):
    result, _ = run(["42", "42", "7"])
    with pytest.raises(ValueError):
        analyze_self_consistency_trace(result, **kwargs)


@pytest.mark.parametrize("field,value", [("trace", []), ("calls_count", 99),
                                         ("final_tier", "pro"), ("tiers_invoked", []),
                                         ("answer", "wrong")])
def test_reject_inconsistent_outputs(field, value):
    result, _ = run(["42", "42", "7"])
    result[field] = value
    with pytest.raises(ValueError):
        analyze_self_consistency_trace(result)


def test_reject_wrong_path_and_premature_stop():
    result, _ = run([str(i) for i in range(9)])
    result["trace"][0]["kind"] = "verify"
    with pytest.raises(ValueError):
        analyze_self_consistency_trace(result)
    result, _ = run(["42", "42", "7"])
    result["trace"][1]["response"] = "8"
    with pytest.raises(ValueError):
        analyze_self_consistency_trace(result)
