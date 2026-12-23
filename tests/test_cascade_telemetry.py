"""Offline generator-metadata contract; no model or network measurements."""
import numpy as np
import pytest

from src.routers.cascade import (
    _result,
    run_self_consistency_cascade,
    run_self_verify_cascade,
)


MISSING = object()
INVALID = [MISSING, None, float("nan"), float("inf"), -float("inf"),
           -1, True, False, np.bool_(True), "1", 1j]


def run_fixture(mode, latencies):
    if mode == "consistency":
        responses = ["1", "2", "3", "42", "42", "7"]
        tiers = ["local"] * 3 + ["flash"] * 3
        helper = run_self_consistency_cascade
    else:
        responses = ["1", "KHÔNG", "2", "maybe", "42"]
        tiers = ["local", "local", "flash", "flash", "pro"]
        helper = run_self_verify_cascade
    calls = []

    def generate_fn(**kwargs):
        i = len(calls)
        calls.append(kwargs)
        meta = {"cost_usd": .1}
        if latencies[i] is not MISSING:
            meta["latency_s"] = latencies[i]
        return responses[i], meta

    result = helper(generate_fn, "q")
    assert result["answer"] == "42"
    assert result["final_tier"] == tiers[-1]
    assert result["calls_count"] == len(tiers) == len(calls)
    assert result["tiers_invoked"] == tiers
    assert [s["tier"] for s in result["trace"]] == tiers
    assert [s["response"] for s in result["trace"]] == responses
    expected_calls = []
    for i, tier in enumerate(tiers):
        if mode == "consistency":
            expected_calls.append(dict(tier=tier, prompt="q", temperature=.7))
        else:
            prompt = (f"Đề bài gốc:\nq\n\nLời giải đang xét:\n{responses[i - 1]}\n\n"
                      "Lời giải trên có đúng với đề bài gốc không? Trả lời CÓ/KHÔNG"
                      if i in (1, 3) else "q")
            expected_calls.append(dict(tier=tier, prompt=prompt))
    assert calls == expected_calls
    assert result["cost_usd"] == pytest.approx(.1 * len(tiers))
    if mode == "verify":
        assert [s.get("kind") for s in result["trace"]] == [None, "verify", None, "verify", None]
        assert [result["trace"][i]["verdict"] for i in (1, 3)] == [False, None]
    return result


@pytest.mark.parametrize("mode,n", [("consistency", 6), ("verify", 5)])
@pytest.mark.parametrize("value", INVALID)
def test_all_unknown_latency_is_not_zero(mode, n, value):
    result = run_fixture(mode, [value] * n)
    assert [s["latency_s"] for s in result["trace"]] == [None] * n
    assert result["latency_s"] is None
    assert result["known_latency_s"] is None
    assert result["unknown_latency_count"] == n


@pytest.mark.parametrize("mode,n", [("consistency", 6), ("verify", 5)])
@pytest.mark.parametrize("value", INVALID)
def test_partial_latency_preserves_observed_sum(mode, n, value):
    latencies = [0., .25, 1., 2., .5, .75][:n]
    latencies[1] = value  # A verification call in self-verify mode.
    result = run_fixture(mode, latencies)
    expected = [None if i == 1 else latency for i, latency in enumerate(latencies)]
    assert [s["latency_s"] for s in result["trace"]] == expected
    assert result["latency_s"] is None
    assert result["known_latency_s"] == pytest.approx(sum(x for x in expected if x is not None))
    assert result["unknown_latency_count"] == 1


@pytest.mark.parametrize("mode,n", [("consistency", 6), ("verify", 5)])
@pytest.mark.parametrize("zero_only", [False, True])
def test_complete_latency_includes_verification_and_valid_zero(mode, n, zero_only):
    latencies = [0.] * n if zero_only else [0., .25, 1., 2., .5, .75][:n]
    result = run_fixture(mode, latencies)
    assert [s["latency_s"] for s in result["trace"]] == latencies
    assert result["latency_s"] == pytest.approx(sum(latencies))
    assert result["known_latency_s"] == pytest.approx(sum(latencies))
    assert result["unknown_latency_count"] == 0


def test_empty_trace_has_no_latency_observations():
    result = _result([], None, "local")
    assert result["latency_s"] is None
    assert result["known_latency_s"] is None
    assert result["unknown_latency_count"] == result["calls_count"] == 0


@pytest.mark.parametrize("helper,n,responses", [
    (run_self_consistency_cascade, 3, ["42", "42", "7"]),
    (run_self_verify_cascade, 2, ["42", "CÓ"]),
])
def test_absent_metadata_on_early_exit(helper, n, responses):
    outputs = iter(responses)
    result = helper(lambda **kwargs: (next(outputs), None), "q")
    assert result["answer"] == "42" and result["final_tier"] == "local"
    assert result["calls_count"] == result["unknown_latency_count"] == n
    assert result["latency_s"] is result["known_latency_s"] is None
