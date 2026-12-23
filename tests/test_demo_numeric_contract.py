"""Defensive demo-client numeric boundaries; synthetic transport, not benchmarks."""
from copy import deepcopy
import socket
from threading import Barrier

import pytest

from demo import ProxyDemoClient, format_metrics_markdown
from demo.app import _finite_number, _ms, _usd


INVALID = [None, True, False, "0", "1.25", "NaN", "", -1, -0.5,
           float("nan"), float("inf"), -float("inf"), 10 ** 400, [], {}]
FIELDS = ("cost_usd", "latency_ms", "router_ms")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network forbidden")
    monkeypatch.setattr(ProxyDemoClient, "_http", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)


def completion(**metadata):
    return {"choices": [{"message": {"content": "answer unchanged"}}],
            "model": "flash", "x_router": metadata}


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("value", INVALID, ids=lambda v: type(v).__name__)
def test_invalid_measurements_become_unknown_without_mutating_response(field, value):
    response = completion(**{field: value}, mode="full", trace=[{"text": "raw full trace"}])
    original = deepcopy(response)
    result = ProxyDemoClient(transport=lambda *args: response).ask("question")
    assert result[field] is None
    assert response["x_router"][field] is value
    assert result["answer"] == "answer unchanged"
    assert result["tier"] == "flash" and result["mode"] == "full"
    assert result["trace"] == original["x_router"]["trace"]
    assert "unknown" in format_metrics_markdown(result)


@pytest.mark.parametrize("value", [0, 0.0, -0.0, 1, 1.25, 1e308])
def test_finite_nonnegative_measurements_preserve_value_and_type(value):
    result = ProxyDemoClient(transport=lambda *args: completion(
        **dict.fromkeys(FIELDS, value))).ask("question")
    for field in FIELDS:
        assert result[field] == value and type(result[field]) is type(value)
    text = format_metrics_markdown(result)
    assert "unknown" not in text.split("\n\n")[0]
    assert "nan" not in text and "inf" not in text


@pytest.mark.parametrize("value", INVALID, ids=lambda v: type(v).__name__)
def test_direct_metrics_formatter_also_defends_measurements(value):
    line = format_metrics_markdown(dict.fromkeys(FIELDS, value)).split("\n\n")[0]
    assert line == "**Chi phí** unknown · **Độ trễ** unknown · **Router** unknown"


def compare(auto_cost, pro_cost, auto_ms=120, pro_ms=305):
    started = Barrier(2, timeout=5)
    def transport(method, path, payload):
        started.wait()
        is_pro = payload["model"] == "pro"
        assert payload["mode"] == "hint"
        return completion(cost_usd=pro_cost if is_pro else auto_cost,
                          latency_ms=pro_ms if is_pro else auto_ms,
                          trace=[{"step": "solve", "text": "secret", "attempt": 1}])
    result = ProxyDemoClient(transport=transport).compare_auto_vs_pro("question", mode="hint")
    assert list(result)[:2] == ["auto", "pro"]
    for side in ("auto", "pro"):
        assert result[side]["answer"] == "answer unchanged"
        assert result[side]["mode"] == "hint"
        assert result[side]["trace"] == [{"step": "solve", "attempt": 1}]
    return result


@pytest.mark.parametrize("bad", INVALID, ids=lambda v: type(v).__name__)
@pytest.mark.parametrize("side", ["auto", "pro"])
def test_invalid_cost_does_not_affect_independent_latency(bad, side):
    result = compare(bad, 0.04) if side == "auto" else compare(0.01, bad)
    assert result["cost_saved_usd"] is None and result["cost_saved_pct"] is None
    assert result["latency_diff_ms"] == 185


@pytest.mark.parametrize("bad", INVALID, ids=lambda v: type(v).__name__)
@pytest.mark.parametrize("side", ["auto", "pro"])
def test_invalid_latency_does_not_affect_independent_cost(bad, side):
    result = compare(1, 4, bad, 305) if side == "auto" else compare(1, 4, 120, bad)
    assert result["latency_diff_ms"] is None
    assert result["cost_saved_usd"] == 3 and result["cost_saved_pct"] == 75


@pytest.mark.parametrize("auto,pro,saved,pct", [
    (0, 0, 0, None), (1, 0, -1, None), (6, 4, -2, -50),
    (0, 1e308, 1e308, 100), (1e308, 1e-308, -1e308, None),
])
def test_signed_savings_zero_denominator_and_percentage_overflow(auto, pro, saved, pct):
    result = compare(auto, pro, 1e308, 0)
    assert result["cost_saved_usd"] == saved
    assert result["cost_saved_pct"] == pct
    assert result["latency_diff_ms"] == -1e308


def test_extreme_negative_metadata_cannot_overflow_subtraction():
    result = compare(-1e308, 1e308, 1e308, -1e308)
    assert all(result[key] is None for key in (
        "cost_saved_usd", "cost_saved_pct", "latency_diff_ms"))


@pytest.mark.parametrize("value", [float("inf"), -float("inf"), float("nan"), 10 ** 400])
def test_derived_nonfinite_values_are_unknown_even_for_signed_renderers(value):
    assert _finite_number(value, signed=True) is None
    assert _usd(value) == _ms(value) == "unknown"
