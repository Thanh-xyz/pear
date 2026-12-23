"""Finite per-call metadata must not escape as infinite cascade totals (offline)."""
import sys

import pytest

from src.routers.cascade import run_self_consistency_cascade, run_self_verify_cascade


def run_case(mode, escalate, metadata, calls):
    if mode == "consistency":
        responses = ["1", "2", "3", "42", "42", "7"] if escalate else ["42", "42", "7"]
        tiers = ["local"] * 3 + (["flash"] * 3 if escalate else [])
        helper = run_self_consistency_cascade
    else:
        responses = ["1", "KHÔNG", "2", "maybe", "42"] if escalate else ["42", "CÓ"]
        tiers = ["local", "local", "flash", "flash", "pro"] if escalate else ["local"] * 2
        helper = run_self_verify_cascade

    def generate_fn(**kwargs):
        i = len(calls)
        calls.append(kwargs["tier"])
        return responses[i], metadata[i]

    try:
        return helper(generate_fn, "q")
    finally:
        # Aggregation must not change dispatch/acceptance, even on overflow.
        assert calls == tiers


@pytest.mark.parametrize("mode,n", [("consistency", 3), ("verify", 2)])
@pytest.mark.parametrize("escalate", [False, True])
@pytest.mark.parametrize("field", ["cost_usd", "latency_s"])
def test_finite_steps_overflow_total(mode, n, escalate, field):
    n = (6 if mode == "consistency" else 5) if escalate else n
    metadata = [{"cost_usd": 0., "latency_s": 0.} for _ in range(n)]
    # Across tiers on escalation; includes verification when self-verifying.
    metadata[0][field] = metadata[-1][field] = 1e308
    with pytest.raises(ValueError, match=rf"{field}.*finite.*overflow"):
        run_case(mode, escalate, metadata, [])


@pytest.mark.parametrize("mode,n", [("consistency", 6), ("verify", 5)])
@pytest.mark.parametrize("missing_index", [0, 1, -1])
def test_partial_latency_still_checks_known_sum(mode, n, missing_index):
    metadata = [{"cost_usd": 0., "latency_s": 1e308} for _ in range(n)]
    del metadata[missing_index]["latency_s"]
    with pytest.raises(ValueError, match=r"known_latency_s.*finite.*overflow"):
        run_case(mode, True, metadata, [])


@pytest.mark.parametrize("mode,n", [("consistency", 6), ("verify", 5)])
@pytest.mark.parametrize("kind", ["zero", "normal", "missing", "partial", "large"])
def test_compatible_schema_routing_and_unknowns(mode, n, kind):
    value = {"zero": 0., "normal": .25, "missing": None,
             "partial": 0., "large": 0.}[kind]
    metadata = [{"cost_usd": value, "latency_s": value} for _ in range(n)]
    if kind == "partial":
        # An unknown cost stays unknown even if the known subset would overflow.
        metadata[0] = {"cost_usd": 1e308, "latency_s": .5}
        metadata[1] = {"cost_usd": 1e308, "latency_s": 0.}
        metadata[-1] = {}
    elif kind == "large":
        metadata[0] = {"cost_usd": sys.float_info.max, "latency_s": sys.float_info.max}
    calls = []
    result = run_case(mode, True, metadata, calls)
    assert set(result) == {"answer", "final_tier", "latency_s", "known_latency_s",
                           "unknown_latency_count", "cost_usd", "calls_count",
                           "tiers_invoked", "trace"}
    assert result["answer"] == "42"
    assert result["final_tier"] == ("flash" if mode == "consistency" else "pro")
    assert result["calls_count"] == n
    assert result["tiers_invoked"] == calls
    assert [{k: step[k] for k in ("cost_usd", "latency_s")} for step in result["trace"]] == [
        {k: meta.get(k) for k in ("cost_usd", "latency_s")} for meta in metadata]
    if kind == "missing":
        assert result["cost_usd"] is result["latency_s"] is result["known_latency_s"] is None
        assert result["unknown_latency_count"] == n
    elif kind == "partial":
        assert result["cost_usd"] is result["latency_s"] is None
        assert result["known_latency_s"] == .5
        assert result["unknown_latency_count"] == 1
    else:
        expected = sys.float_info.max if kind == "large" else n * value
        assert result["cost_usd"] == result["latency_s"] == result["known_latency_s"] == expected
        assert result["unknown_latency_count"] == 0
