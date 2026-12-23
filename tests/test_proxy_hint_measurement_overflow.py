"""Hint HTTP measurement bounds and privacy, using an injected offline pipeline."""
import json
import socket
import sys
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from proxy.app import create_app


MEASUREMENTS = ("cost_usd", "latency_s", "latency_ms", "similarity")
SECRET = "INTERNAL_SOLVE_PARSED_ERROR_AP381"


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Only in-process HTTP is allowed")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", blocked)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", blocked)


def hint_response(trace):
    result = {
        "tier": "flash", "answer": "Try a diagram.", "mode": "hint",
        "tokens_in": 10, "tokens_out": 3, "cost_usd": 0.002,
        "latency_ms": 12.5, "router_ms": 1.2, "trace": trace,
    }
    pipeline = SimpleNamespace(answer=lambda *args, **kwargs: result)
    with TestClient(create_app(pipeline=pipeline), raise_server_exceptions=False) as client:
        response = client.post("/v1/chat/completions", json={
            "mode": "hint", "messages": [{"role": "user", "content": "A hint please"}],
        })
    assert response.status_code == 200, response.text
    assert SECRET not in response.text
    body = response.json()
    json.dumps(body, allow_nan=False)
    # week06:32/42: OpenAI envelope plus cost, latency and public chain trace.
    assert body["object"] == "chat.completion"
    assert body["choices"][0]["message"] == {
        "role": "assistant", "content": "Try a diagram.",
    }
    assert body["usage"] == {
        "prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13,
    }
    assert {key: body["x_router"][key] for key in (
        "cost_usd", "latency_ms", "router_ms",
    )} == {"cost_usd": 0.002, "latency_ms": 12.5, "router_ms": 1.2}
    return body["x_router"]["trace"]


@pytest.mark.parametrize("field", (*MEASUREMENTS, "router_ms"))
@pytest.mark.parametrize("bad", [
    pytest.param(10**1000, id="huge-int"), True, False, -1, -0.5,
    float("inf"), float("-inf"), float("nan"), "1", {}, [],
])
def test_invalid_measurements_are_omitted_without_leaking_trace(field, bad):
    step = {
        "step": "solve", "tier": "flash", field: bad,
        "Solve": SECRET, "text": SECRET, "parsed_json": {"answer": SECRET},
        "error": SECRET, "future_field": SECRET,
    }
    assert hint_response([step]) == [{"step": "solve", "tier": "flash"}]
    assert step[field] is bad  # Sanitization must not mutate the shared trace.


@pytest.mark.parametrize("field", MEASUREMENTS)
@pytest.mark.parametrize("value", [0, 0.0, 1, 0.25, None, sys.float_info.max])
def test_valid_and_unknown_measurements_are_preserved(field, value):
    assert hint_response([{"step": "cache_hit", field: value}]) == [
        {"step": "cache_hit", field: value},
    ]


def test_large_integer_counts_remain_exact_and_router_ms_is_not_newly_public():
    counts = dict.fromkeys(
        ("attempt", "input_tokens", "output_tokens", "thinking_tokens"), 10**1000,
    )
    assert hint_response([{"step": "solve", **counts, "router_ms": 1.2}]) == [
        {"step": "solve", **counts},
    ]
