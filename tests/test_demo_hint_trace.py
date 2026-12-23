"""Client boundary checks using only synthetic, in-process transports."""
from copy import deepcopy

import pytest

from demo import ProxyDemoClient, format_trace_markdown


SECRET = "INTERNAL_TRACE_CANARY_056"
ANSWER = "Try drawing a diagram."
PUBLIC = {
    "step": "solve", "tier": "pro", "attempt": 2,
    "input_tokens": 0, "output_tokens": 12, "thinking_tokens": None,
    "cost_usd": None, "latency_s": 0.25, "latency_ms": 250.0,
}


def ask(trace, requested="hint", reported="hint"):
    response = {
        "choices": [{"message": {"content": ANSWER}}],
        "x_router": {"mode": reported, "trace": trace},
    }
    original = deepcopy(response)

    def transport(method, path, payload):
        assert (method, path) == ("POST", "/v1/chat/completions")
        assert payload["mode"] == requested
        return response

    result = ProxyDemoClient(transport=transport).ask("Give a hint", mode=requested)
    assert response == original
    assert result["answer"] == ANSWER
    return result


@pytest.mark.parametrize("requested,reported", [
    ("hint", "hint"), ("hint", "full"), ("hint", None),
    ("full", "hint"),
])
def test_either_hint_mode_requires_public_allowlist(requested, reported):
    trace = [{
        **PUBLIC, "text": SECRET, "solution": SECRET, "prompt": SECRET,
        "answer": SECRET, "error": SECRET, "future_field": SECRET,
        "analyze": {"parsed": SECRET}, "verify": [{"answer": SECRET}],
        "parsed": {"Analyze": SECRET, "Verify": SECRET},
        "nested": [{"future_field": SECRET}],
    }]
    result = ask(trace, requested, reported)
    assert result["mode"] == "hint"
    assert result["trace"] == [PUBLIC]
    assert SECRET not in str(result["trace"])
    assert SECRET not in format_trace_markdown(result["trace"])
    assert SECRET not in format_trace_markdown(trace)


@pytest.mark.parametrize("requested", ["hint", "full"])
def test_unexpected_response_mode_is_rejected_without_exposing_trace(requested):
    # AP454's strict control contract rejects unknown modes; these are not
    # successful sanitization cases. Valid/null modes remain covered above.
    response = {
        "choices": [{"message": {"content": ANSWER}}],
        "x_router": {"mode": "unexpected", "trace": [{"text": SECRET}]},
    }
    original = deepcopy(response)

    def transport(method, path, payload):
        assert (method, path) == ("POST", "/v1/chat/completions")
        assert payload["mode"] == requested
        return response

    with pytest.raises(ValueError) as caught:
        ProxyDemoClient(transport=transport).ask("Give a hint", mode=requested)
    assert str(caught.value) == "Invalid proxy response: mode must be full, hint or null"
    assert SECRET not in str(caught.value)
    assert response == original


@pytest.mark.parametrize("trace", [None, {}, {"step": SECRET}, SECRET, 42, True, (SECRET,)])
def test_malformed_trace_is_empty_and_safe_for_direct_formatter(trace):
    if trace is None:
        assert ask(trace)["trace"] == []
    else:
        with pytest.raises(ValueError, match="trace must be"):
            ask(trace)
    assert format_trace_markdown(trace) == "Chưa có dữ liệu về các bước xử lý."


def test_nested_public_fields_and_malformed_elements_are_discarded():
    poisoned = {key: {"nested": [SECRET]} for key in PUBLIC}
    poisoned.update({"match_type": [SECRET], "similarity": {"answer": SECRET}})
    trace = [SECRET, [SECRET], None, 3, poisoned, {
        "step": "verify", "attempt": True, "input_tokens": SECRET,
        "output_tokens": -1, "cost_usd": SECRET, "latency_s": [SECRET],
        "latency_ms": {"answer": SECRET}, "similarity": False,
        "error": {"raw": SECRET},
    }]
    with pytest.raises(ValueError, match="trace must be"):
        ask(trace)
    result = ask(trace[4:])
    assert result["trace"] == [{}, {"step": "verify"}]
    assert SECRET not in str(result["trace"])
    assert SECRET not in format_trace_markdown(result["trace"])
    assert SECRET not in format_trace_markdown(trace)


@pytest.mark.parametrize("invalid", [-1, True, "0", float("inf"), float("-inf")])
def test_measurements_reject_invalid_scalar_types_and_values(invalid):
    assert ask([{"step": "solve", "cost_usd": invalid}])["trace"] == [{"step": "solve"}]


def test_nan_measurement_is_dropped():
    # NaN cannot be equality-compared for the shared-response assertion in ask().
    response = {"choices": [{"message": {"content": ANSWER}}],
                "x_router": {"trace": [{"cost_usd": float("nan")}]}}
    result = ProxyDemoClient(transport=lambda *args: response).ask("Hint", mode="hint")
    assert result["trace"] == [{}]


def test_cache_zero_and_unknown_metadata_are_preserved():
    metadata = {"step": "cache_hit", "match_type": "exact", "similarity": 1.0,
                "latency_ms": 0, "cost_usd": None, "input_tokens": 0}
    assert ask([{**metadata, "future_field": SECRET}])["trace"] == [metadata]
    assert format_trace_markdown([metadata]) == "1. **cache_hit** · exact · độ tương đồng 1.000"


def test_full_mode_retains_original_trace_and_answer():
    trace = [{**PUBLIC, "text": SECRET, "parsed": {"answer": SECRET}}]
    result = ask(trace, "full", "full")
    assert result["trace"] == trace
    assert SECRET in str(result["trace"])
    assert SECRET not in format_trace_markdown(result["trace"])
