"""Scripted offline response-error boundary; no model calls."""
from types import MappingProxyType

import pytest

from src.routers.cascade import run_self_consistency_cascade


def run(outputs, **options):
    calls = []
    stream = iter(outputs)

    def generate(**kwargs):
        calls.append(kwargs)
        return next(stream)

    return run_self_consistency_cascade(generate, " q ", **options), calls


@pytest.mark.parametrize("marker", [True, "timeout", {"type": "transport"}])
@pytest.mark.parametrize("nested", [False, True])
def test_two_identical_error_responses_cannot_vote(marker, nested):
    metadata = {"extra": {"error": marker}} if nested else {"error": marker}
    metadata.update(cost_usd=.125, latency_s=.5)
    result, calls = run([
        ("42", MappingProxyType(metadata)), ("42", metadata), (None, {}),
        ("7", {}), ("7", {}), (None, {}),
    ])
    assert result["answer"] == "7"
    assert result["final_tier"] == "flash"
    assert result["calls_count"] == len(calls) == 6
    assert [s["response"] for s in result["trace"]][:3] == ["42", "42", None]
    assert all(s["response_error"] is True for s in result["trace"][:2])
    assert all("response_error" not in s for s in result["trace"][2:])
    assert result["cost_usd"] is result["latency_s"] is None
    assert result["known_latency_s"] == 1
    assert result["unknown_latency_count"] == 4
    assert all(c["temperature"] == .7 and c["prompt"] == " q " for c in calls)


def test_one_valid_vote_and_missing_answer_do_not_lower_threshold():
    result, calls = run([
        ("42", {}), ("42", {"error": True}), (None, {}),
        ("8", {}), ("9", {}), (None, {}),
        ("10", {}), ("11", {}), ("12", {}),
    ])
    assert result["final_tier"] == "pro"
    assert result["answer"] == "12"
    assert result["calls_count"] == len(calls) == 9


def test_all_pro_errors_have_no_fallback_but_keep_full_telemetry():
    outputs = [(str(i), {"cost_usd": .125, "latency_s": .5}) for i in range(6)]
    outputs += [("42", {"error": "failed", "cost_usd": .125, "latency_s": .5})] * 3
    result, calls = run(outputs)
    assert result["answer"] is None
    assert result["final_tier"] == "pro"
    assert result["calls_count"] == len(calls) == 9
    assert result["cost_usd"] == 1.125
    assert result["latency_s"] == result["known_latency_s"] == 4.5
    assert result["unknown_latency_count"] == 0
    assert [s["response"] for s in result["trace"]] == [r for r, _ in outputs]


def test_fallback_uses_last_nonerror_pro_response():
    outputs = [(str(i), {}) for i in range(8)] + [("error text", {"error": True})]
    result, _ = run(outputs)
    assert result["answer"] == "7"
    assert result["calls_count"] == 9


@pytest.mark.parametrize("metadata", [None, {}, {"error": None}, {"error": False},
                                      {"error": ""}, {"error": {}},
                                      {"usage_missing": True},
                                      {"extra": {"usage_missing": True}}])
def test_absent_error_and_unknown_usage_do_not_invalidate_votes(metadata):
    result, calls = run([("42", metadata), ("42", metadata), (None, metadata)])
    assert result["answer"] == "42"
    assert result["final_tier"] == "local"
    assert result["calls_count"] == len(calls) == 3
    assert result["cost_usd"] is result["latency_s"] is None
    assert all(set(s) == {"tier", "response", "latency_s", "cost_usd"}
               for s in result["trace"])


def test_error_with_usage_missing_overrides_numeric_default_cost():
    outputs = [(str(i), {"cost_usd": .125, "latency_s": .5}) for i in range(9)]
    outputs[0] = ("42", {"error": True, "cost_usd": 0, "usage_missing": True})
    result, _ = run(outputs)
    assert result["answer"] == "8"
    assert result["cost_usd"] is result["latency_s"] is None
    assert result["known_latency_s"] == 4
    assert result["unknown_latency_count"] == 1
