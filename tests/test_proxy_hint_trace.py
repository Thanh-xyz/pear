"""HTTP hint trace privacy regression tests; no external transport is allowed."""
from copy import deepcopy
import socket
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from proxy.app import create_app

SECRET = "INTERNAL_SOLVE_VERIFY_SECRET_84612"
CHAT = "/v1/chat/completions"


@pytest.fixture(autouse=True)
def block_external_transport(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("External network is forbidden in hint trace tests")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", blocked)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", blocked)


def post(client, mode):
    return client.post(CHAT, json={
        "mode": mode, "messages": [{"role": "user", "content": "Give a hint"}],
    })


def test_hint_hides_internal_content_and_full_preserves_shared_trace():
    metadata = {
        "step": "solve", "tier": "pro", "attempt": 2,
        "input_tokens": 30, "output_tokens": 12, "thinking_tokens": None,
        "cost_usd": 0.002, "latency_s": 0.25,
    }
    trace = [{
        **metadata, "text": SECRET, "prompt": SECRET, "solution": SECRET,
        "response": {"text": SECRET}, "parsed": {"answer": SECRET},
        "error": SECRET, "future_field": [{"nested": SECRET}],
    }, {"step": "verify", "tier": "flash", "text": SECRET},
        {"step": "tutor", "tier": "pro", "text": "Try drawing a diagram."}]
    result = {"tier": "pro", "answer": "Try drawing a diagram.", "trace": trace}
    original = deepcopy(result)
    pipeline = SimpleNamespace(answer=Mock(return_value=result))
    with TestClient(create_app(pipeline=pipeline)) as client:
        hint = post(client, "hint")
        assert hint.status_code == 200
        assert SECRET not in hint.text
        body = hint.json()
        assert body["choices"][0]["message"]["content"] == result["answer"]
        assert body["x_router"]["trace"] == [
            metadata, {"step": "verify", "tier": "flash"},
            {"step": "tutor", "tier": "pro"},
        ]
        assert result == original
        full = post(client, "full")
        assert full.status_code == 200
        assert full.json()["x_router"]["trace"] == original["trace"]
        assert SECRET in full.text
        assert result == original
    assert [call.kwargs["mode"] for call in pipeline.answer.call_args_list] == ["hint", "full"]


@pytest.mark.parametrize("reported_mode", ["full", "hint"])
def test_hint_request_cannot_be_downgraded_by_pipeline_mode(reported_mode):
    result = {"tier": "flash", "answer": "A hint", "mode": reported_mode,
              "trace": [{"step": "solve", "text": SECRET}]}
    with TestClient(create_app(pipeline=SimpleNamespace(answer=lambda *a, **k: result))) as client:
        response = post(client, "hint")
    assert response.status_code == 200
    assert SECRET not in response.text
    assert response.json()["x_router"]["trace"] == [{"step": "solve"}]


def test_hint_rejects_nested_or_wrong_type_values_even_for_allowed_keys():
    poisoned = {key: {"text": SECRET} for key in (
        "step", "tier", "attempt", "input_tokens", "output_tokens", "thinking_tokens",
        "cost_usd", "latency_s", "latency_ms", "match_type", "similarity",
    )}
    trace = [poisoned, {"step": "verify", "input_tokens": SECRET, "attempt": True,
                        "cost_usd": -1, "latency_s": float("inf")},
             SECRET, [SECRET], None]
    result = {"tier": "pro", "answer": "A hint", "trace": trace}
    with TestClient(create_app(pipeline=SimpleNamespace(answer=lambda *a, **k: result))) as client:
        response = post(client, "hint")
    assert response.status_code == 200
    assert SECRET not in response.text
    assert response.json()["x_router"]["trace"] == [{}, {"step": "verify"}]


def test_hint_preserves_cache_metadata_and_known_zero_vs_unknown():
    trace = [{"step": "cache_hit", "match_type": "exact", "similarity": 1.0,
              "latency_ms": 0.0, "cost_usd": None, "input_tokens": 0,
              "output_tokens": None, "text": SECRET}]
    result = {"tier": "local", "answer": "A hint", "trace": trace}
    with TestClient(create_app(pipeline=SimpleNamespace(answer=lambda *a, **k: result))) as client:
        response = post(client, "hint")
    assert response.status_code == 200
    assert response.json()["x_router"]["trace"] == [{
        key: value for key, value in trace[0].items() if key != "text"
    }]


@pytest.mark.parametrize("trace", [None, {}, "invalid"])
def test_hint_malformed_trace_is_empty(trace):
    result = {"tier": "local", "answer": "A hint", "trace": trace}
    with TestClient(create_app(pipeline=SimpleNamespace(answer=lambda *a, **k: result))) as client:
        response = post(client, "hint")
    assert response.status_code == 200
    assert response.json()["x_router"]["trace"] == []
