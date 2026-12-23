"""Synthetic response-envelope contracts; no HTTP or model inference."""
from collections import UserDict
from copy import deepcopy
import socket

import pytest

from demo import ProxyDemoClient, format_trace_markdown


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("HTTP/network forbidden")
    monkeypatch.setattr(ProxyDemoClient, "_http", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)


def completion(**extra):
    return {"choices": [{"message": {"content": "public answer"}}], **extra}


def ask(response, mode="full"):
    def transport(method, path, payload):
        assert (method, path) == ("POST", "/v1/chat/completions")
        assert payload["mode"] == mode
        return response
    return ProxyDemoClient(transport=transport).ask("question", mode=mode)


@pytest.mark.parametrize("response", [None, [], [1], "private payload", 1, False])
def test_non_mapping_response_is_controlled(response):
    with pytest.raises(ValueError, match="^Invalid proxy response: expected mapping$"):
        ask(response)


@pytest.mark.parametrize("choices", [None, [], {}, {0: {"message": {"content": "x"}}},
                                       "abc", 1, True, [None], [[]], ["abc"],
                                       [{"message": None}], [{"message": []}],
                                       [{"message": "abc"}], [{"message": {}}]])
def test_choices_and_message_are_validated(choices):
    with pytest.raises(ValueError, match="^Missing answer in proxy response$"):
        ask({"choices": choices})


@pytest.mark.parametrize("field", ["x_router", "usage"])
@pytest.mark.parametrize("value", [[], [1], "", "private payload", 0, False, ()])
@pytest.mark.parametrize("mode", ["full", "hint"])
def test_optional_envelopes_reject_malformed_even_when_falsy(field, value, mode):
    response = completion(**{field: value})
    original = deepcopy(response)
    with pytest.raises(ValueError, match=f"^Invalid proxy response: {field} must be a mapping or null$"):
        ask(response, mode)
    assert response == original


@pytest.mark.parametrize("trace", [{}, {"step": "secret"}, "", "secret", 0, False,
                                   (), [None], ["secret"], [[]], [{"step": "solve"}, 1]])
@pytest.mark.parametrize("mode", ["full", "hint"])
def test_trace_structure_is_rejected_before_rendering_or_hint_filter(trace, mode):
    response = completion(x_router={"trace": trace})
    original = deepcopy(response)
    with pytest.raises(ValueError, match="^Invalid proxy response: trace must be a list of mappings or null$"):
        ask(response, mode)
    assert response == original


@pytest.mark.parametrize("extra", [{}, {"usage": None, "x_router": None},
                                   {"usage": {}, "x_router": {"trace": None}},
                                   {"x_router": {"trace": []}}])
def test_missing_null_and_empty_optional_fields_keep_unknown(extra):
    response = completion(**extra)
    original = deepcopy(response)
    result = ask(response)
    assert result["usage"] == dict.fromkeys(("prompt_tokens", "completion_tokens", "total_tokens"))
    assert all(result[key] is None for key in ("cost_usd", "latency_ms", "router_ms", "tier", "route_reason"))
    assert result["trace"] == [] and result["mode"] == "full"
    assert result["cached"] is False  # Existing demo default, not measured telemetry.
    assert response == original


@pytest.mark.parametrize("mode", ["hint", "full"])
def test_mapping_contract_valid_telemetry_allowlist_and_no_mutation(mode):
    trace = [UserDict(step="solve", attempt=1, text="INTERNAL", future={"secret": "INTERNAL"})]
    response = UserDict(completion(
        usage=UserDict(prompt_tokens=0, completion_tokens=8, total_tokens=8, extra=None),
        x_router=UserDict(trace=trace, cost_usd=0.0, latency_ms=2.5, router_ms=0,
                         tier="flash", mode="full", cached=True, route_reason="cache_hit")))
    response["choices"][0] = UserDict(message=UserDict(content="public answer"))
    original = deepcopy(response)
    result = ask(response, mode)
    assert result["answer"] == "public answer"
    assert result["usage"] == {"prompt_tokens": 0, "completion_tokens": 8, "total_tokens": 8, "extra": None}
    assert (result["cost_usd"], result["latency_ms"], result["router_ms"]) == (0.0, 2.5, 0)
    assert (result["tier"], result["cached"], result["route_reason"]) == ("flash", True, "cache_hit")
    assert result["mode"] == mode
    if mode == "hint":
        assert result["trace"] == [{"step": "solve", "attempt": 1}]
        assert "INTERNAL" not in str(result["trace"])
    else:
        assert result["trace"] == trace
    assert response == original


def test_default_http_path_is_blocked():
    with pytest.raises(AssertionError, match="HTTP/network forbidden"):
        ProxyDemoClient().ask("question")


@pytest.mark.parametrize("field", ["cost_usd", "latency_s", "latency_ms", "similarity"])
@pytest.mark.parametrize("mode", ["full", "hint"])
def test_overflowing_trace_measurement_is_dropped_from_public_metadata(field, mode):
    trace = [{"step": "solve", "tier": "flash", "attempt": 1, field: 10 ** 400}]
    response = completion(x_router={"trace": trace})
    original = deepcopy(response)
    result = ask(response, mode)
    public = {"step": "solve", "tier": "flash", "attempt": 1}
    assert result["trace"] == ([public] if mode == "hint" else trace)
    expected = "1. **solve** · flash · lần 1 · unknown · unknown"
    assert format_trace_markdown(result["trace"]) == expected
    assert format_trace_markdown(trace) == expected
    # Similarity is displayed only for cache traces; exercise that branch too.
    assert format_trace_markdown([{"step": "cache_hit", "similarity": 10 ** 400}]) == (
        "1. **cache_hit** · unknown · độ tương đồng unknown")
    assert response == original


@pytest.mark.parametrize("mode", ["full", "hint"])
def test_mapping_trace_is_displayed_in_both_modes(mode):
    trace = [UserDict(step="solve", tier="flash", attempt=1, latency_ms=2)]
    response = completion(x_router={"trace": trace})
    original = deepcopy(response)
    result = ask(response, mode)
    assert result["trace"] == trace
    expected = "1. **solve** · flash · lần 1 · unknown · 2.00 ms"
    assert format_trace_markdown(result["trace"]) == expected
    assert format_trace_markdown(trace) == expected
    assert response == original
