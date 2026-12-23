"""Offline integration smoke regression for the consensus container guard."""
from src.routers.cascade import run_self_consistency_cascade


def test_cascade_passes_separate_responses_and_preserves_pro_fallback():
    calls = []
    stream = iter(["111", "222", "333", "444", "555", "666", "777", "888", "999"])

    def generate(**kwargs):
        calls.append(kwargs)
        return next(stream), None

    result = run_self_consistency_cascade(generate, "synthetic")
    assert result["answer"] == "999"
    assert result["final_tier"] == "pro"
    assert result["calls_count"] == len(calls) == 9
    assert result["tiers_invoked"] == ["local"] * 3 + ["flash"] * 3 + ["pro"] * 3
    assert result["latency_s"] is None and result["cost_usd"] is None
