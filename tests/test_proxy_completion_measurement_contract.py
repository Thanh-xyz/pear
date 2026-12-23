"""Top-level completion measurements: offline HTTP boundary, not a benchmark."""
import json
import socket
import sys
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from proxy.app import create_app


FIELDS = ("cost_usd", "latency_ms", "router_ms")
BASE = dict(zip(FIELDS, (0.002, 12.5, 1.2)))
INVALID = [
    pytest.param(float("nan"), id="nan"),
    pytest.param(float("inf"), id="positive-infinity"),
    pytest.param(float("-inf"), id="negative-infinity"),
    -1, -0.5, True, False, "0", "1.25", "", [], {},
    pytest.param(10**1000, id="overflow-integer"),
    pytest.param(-10**1000, id="negative-overflow-integer"),
    pytest.param(int(sys.float_info.max) + 1, id="just-above-float-range"),
]


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Only in-process ASGI transport is permitted")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", blocked)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", blocked)


def reject_constant(value):
    raise AssertionError(f"Non-standard JSON constant: {value}")


def assert_completion(mode, measurements, expected, model="auto"):
    trace = [{"step": "solve", "tier": "flash", "text": "PRIVATE_AP431"}]
    result = {
        "tier": "flash", "answer": "Try a diagram.", "mode": mode,
        "tokens_in": 10, "tokens_out": 3, "trace": trace,
        "route_reason": "fixture", "cached": False, **measurements,
    }
    original = dict(result)
    original_trace = deepcopy(trace)
    pipeline = SimpleNamespace(answer=Mock(return_value=result))
    with TestClient(create_app(pipeline=pipeline), raise_server_exceptions=False) as client:
        # Reusing the same source mapping also checks that serialization is pure.
        for _ in range(2):
            response = client.post("/v1/chat/completions", json={
                "model": model, "mode": mode,
                "messages": [{"role": "user", "content": "A hint please"}],
            })
            assert response.status_code == 200, response.text
            body = json.loads(response.text, parse_constant=reject_constant)
            json.dumps(body, allow_nan=False)
            router = body["x_router"]
            assert {field: router[field] for field in FIELDS} == expected
            for field, value in expected.items():
                assert type(router[field]) is type(value)
            assert router["tier"] == "flash"
            assert router["requested_model"] == model
            assert body["usage"] == {
                "prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13,
            }
            assert body["choices"][0]["message"]["content"] == "Try a diagram."
            if mode == "hint":
                assert router["trace"] == [{"step": "solve", "tier": "flash"}]
                assert "PRIVATE_AP431" not in response.text
            else:
                assert router["trace"] == original_trace
    assert pipeline.answer.call_count == 2
    for call in pipeline.answer.call_args_list:
        assert call.args == ("A hint please",)
        assert call.kwargs == {"mode": mode, "force_tier": None if model == "auto" else model}
    assert set(result) == set(original)
    assert all(result[key] is value for key, value in original.items())
    assert trace == original_trace


@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("bad", INVALID)
def test_invalid_measurement_is_null_independently(mode, field, bad):
    assert_completion(mode, {**BASE, field: bad}, {**BASE, field: None})


@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("value", [
    0, 0.0, -0.0, 1, 0.25, None, sys.float_info.max,
    pytest.param(int(sys.float_info.max), id="max-exact-integer"),
    pytest.param(5e-324, id="subnormal"),
])
def test_valid_and_unknown_measurements_are_preserved(mode, field, value):
    assert_completion(mode, {**BASE, field: value}, {**BASE, field: value})


@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("model", ["auto", "flash"])
def test_missing_measurements_stay_null(mode, model):
    assert_completion(mode, {}, dict.fromkeys(FIELDS), model)


@pytest.mark.parametrize("mode", ["full", "hint"])
def test_simultaneously_invalid_measurements_are_null(mode):
    assert_completion(mode, dict(zip(FIELDS, (float("nan"), float("inf"), 10**1000))),
                      dict.fromkeys(FIELDS))
