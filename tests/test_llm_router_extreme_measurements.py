"""Offline normalization boundaries, separate from aggregate overflow policy."""
from types import MappingProxyType, SimpleNamespace
from unittest.mock import Mock

import pytest

from src.routers.llm_router import LLMRouter, _measurement


HUGE = 10**1000
TOKEN_KEYS = ("input_tokens", "output_tokens", "thinking_tokens")


@pytest.mark.parametrize("wrap", [MappingProxyType, lambda d: SimpleNamespace(**d)],
                         ids=["mapping", "object"])
@pytest.mark.parametrize("metric", ["cost_usd", "latency_s", "both"])
def test_unrepresentable_metrics_do_not_change_routing(wrap, metric):
    response = {
        "text": '{"difficulty": 3, "reason": "valid"}',
        "cost_usd": 0.125, "latency_s": 0.5,
        **dict.fromkeys(TOKEN_KEYS, HUGE),
    }
    for key in ("cost_usd", "latency_s"):
        if metric in (key, "both"):
            response[key] = HUGE
    client = Mock()
    client.generate.return_value = wrap(response)
    router = LLMRouter(client_factory=lambda tier: client)
    tiers, observations = router.route_with_telemetry(["offline question"], 0.5)
    assert tiers == [1]
    observation, = observations
    assert observation["difficulty"] == 3
    assert observation["reason"] == "valid"
    assert observation["error"] is None and not observation["parse_error"]
    for key in TOKEN_KEYS:
        assert observation[key] == HUGE and type(observation[key]) is int
    for key in ("cost_usd", "latency_s"):
        assert observation[key] == (None if metric in (key, "both") else response[key])
    summary = router.telemetry_summary()
    unknown_cost = metric in ("cost_usd", "both")
    assert summary["total_router_cost_usd"] == (None if unknown_cost else 0.125)
    assert summary["known_router_cost_usd"] == (None if unknown_cost else 0.125)
    assert summary["unknown_cost_calls"] == int(unknown_cost)
    for key in ("mean_router_latency_s", "p50_router_latency_s", "p95_router_latency_s"):
        assert summary[key] == (None if metric in ("latency_s", "both") else 0.5)
    assert summary["difficulty_counts"] == {3: 1}


@pytest.mark.parametrize("wrap", [MappingProxyType, lambda d: SimpleNamespace(**d)],
                         ids=["mapping", "object"])
@pytest.mark.parametrize("flag", ["usage_missing", "prior_attempt_usage_unknown"])
def test_usage_unknown_flags_still_override_extreme_counts(wrap, flag):
    response = {
        "text": '{"difficulty": 2}', "cost_usd": 0.25, "latency_s": HUGE,
        "extra": {flag: True}, **dict.fromkeys(TOKEN_KEYS, HUGE),
    }
    client = Mock()
    client.generate.return_value = wrap(response)
    router = LLMRouter(client_factory=lambda tier: client)
    assert router.route(["offline question"], 0.5) == [0]
    observation, = router.telemetry
    assert observation["cost_usd"] is observation["latency_s"] is None
    for key in TOKEN_KEYS:
        assert observation[key] == (None if flag == "usage_missing" else HUGE)
    summary = router.telemetry_summary()
    assert summary["unknown_cost_calls"] == 1
    assert summary["total_router_cost_usd"] is summary["known_router_cost_usd"] is None
    assert summary["mean_router_latency_s"] is None


@pytest.mark.parametrize("value,expected", [
    (HUGE, HUGE), (0, 0), (7, 7), (-HUGE, None), (-1, None),
    (True, None), (False, None), (1.0, None), ("1", None), (None, None),
], ids=["huge", "zero", "positive", "negative-huge", "negative", "true", "false",
        "float", "string", "missing"])
def test_exact_token_count_policy(value, expected):
    result = _measurement(value, tokens=True)
    assert result == expected
    if expected is not None:
        assert type(result) is int


@pytest.mark.parametrize("value,expected", [
    (HUGE, None), (-HUGE, None), (float("inf"), None), (float("nan"), None),
    (-1, None), (True, None), (False, None), ("1", None), (None, None),
    (0, 0.0), (2, 2.0), (0.25, 0.25), (1e308, 1e308),
], ids=["huge", "negative-huge", "inf", "nan", "negative", "true", "false",
        "string", "missing", "zero", "integer", "fraction", "large-finite"])
def test_float_metric_policy(value, expected):
    result = _measurement(value)
    assert result == expected
    if expected is not None:
        assert type(result) is float
