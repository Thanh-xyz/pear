"""Synthetic-only checks of temperature preflight and unchanged tier schedules."""
import socket

import numpy as np
import pytest

from src.routers.cascade import run_self_consistency_cascade


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("network is forbidden in temperature domain tests")

    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)


@pytest.mark.parametrize("temperature", [
    -0.7, -1, -np.nextafter(0.0, 1.0), np.float64(-0.7),
    True, False, np.bool_(True), np.bool_(False),
    float("nan"), float("inf"), float("-inf"),
    10**1000, -(10**1000), "0.7", None, 0.7j,
], ids=[
    "negative-float", "negative-int", "negative-subnormal", "numpy-negative",
    "true", "false", "numpy-true", "numpy-false",
    "nan", "positive-infinity", "negative-infinity",
    "huge-positive-int", "huge-negative-int", "string", "none", "complex",
])
def test_invalid_temperature_rejected_before_dispatch(temperature):
    calls = []

    def generate_fn(**kwargs):
        calls.append(kwargs)
        return "42", None

    with pytest.raises(ValueError, match="temperature.*finite real number"):
        run_self_consistency_cascade(generate_fn, "synthetic", temperature=temperature)
    assert calls == []


@pytest.mark.parametrize("temperature", [0, 0.0, -0.0, 0.7, np.float64(0.7)])
@pytest.mark.parametrize("responses,tiers,answer", [
    (["42", "42", "7"], ["local"] * 3, "42"),
    (["1", "2", "3", "42", "42", "7"],
     ["local"] * 3 + ["flash"] * 3, "42"),
    (list("abcdef") + ["42", "42", "7"],
     ["local"] * 3 + ["flash"] * 3 + ["pro"] * 3, "42"),
    (list("abcdefghi"), ["local"] * 3 + ["flash"] * 3 + ["pro"] * 3, "i"),
])
def test_valid_temperature_preserves_votes_and_tier_schedule(temperature, responses, tiers, answer):
    calls = []

    def generate_fn(**kwargs):
        calls.append(kwargs)
        return responses[len(calls) - 1], None

    result = run_self_consistency_cascade(generate_fn, "synthetic", temperature=temperature)
    assert result["answer"] == answer
    assert result["final_tier"] == tiers[-1]
    assert result["tiers_invoked"] == tiers
    assert result["calls_count"] == len(calls) == len(responses)
    assert [step["response"] for step in result["trace"]] == responses
    assert result["cost_usd"] is result["latency_s"] is None
    for call in calls:
        assert call["temperature"] is temperature
        assert call["prompt"] == "synthetic"
