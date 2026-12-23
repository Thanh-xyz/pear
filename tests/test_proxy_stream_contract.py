"""Strict non-streaming contract, exercised entirely in-process."""
import socket
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from proxy.app import create_app
from proxy.store import RequestStore

CHAT = "/v1/chat/completions"
MESSAGES = [{"role": "user", "content": "Synthetic question"}]


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("External transport is forbidden")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", blocked)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", blocked)


@pytest.mark.parametrize("model", ["auto", "local", "flash", "pro"])
@pytest.mark.parametrize("stream_fields", [{}, {"stream": False}], ids=["omitted", "false"])
def test_non_streaming_preserves_completion_and_routing(model, stream_fields):
    tier = "flash" if model == "auto" else model
    answer = Mock(return_value={
        "tier": tier, "answer": "Synthetic answer", "tokens_in": 3,
        "tokens_out": 2, "trace": [{"step": "mock", "tier": tier}],
    })
    with TestClient(create_app(pipeline=SimpleNamespace(answer=answer))) as client:
        response = client.post(CHAT, json={
            "model": model, "messages": MESSAGES, **stream_fields,
        })
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    body = response.json()
    assert body["id"].startswith("chatcmpl-")
    assert body["object"] == "chat.completion"
    assert type(body["created"]) is int
    assert body["model"] == tier
    assert body["choices"] == [{
        "index": 0, "message": {"role": "assistant", "content": "Synthetic answer"},
        "finish_reason": "stop",
    }]
    assert body["usage"] == {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5}
    assert body["x_router"]["requested_model"] == model
    assert body["x_router"]["tier"] == tier
    assert body["x_router"]["trace"] == [{"step": "mock", "tier": tier}]
    answer.assert_called_once_with(
        "Synthetic question", mode="full", force_tier=None if model == "auto" else model,
    )


@pytest.mark.parametrize("model", ["auto", "local", "flash", "pro"])
def test_stream_true_rejected_without_pipeline_or_telemetry(model):
    with RequestStore(":memory:") as store:
        answer = Mock(side_effect=AssertionError("Pipeline must not run"))
        pipeline = SimpleNamespace(answer=answer, store=store)
        with TestClient(create_app(pipeline=pipeline)) as client:
            before = client.get("/stats").json()
            response = client.post(CHAT, json={
                "model": model, "messages": MESSAGES, "stream": True,
            })
            assert response.status_code == 400
            assert "Streaming is not supported" in response.json()["detail"]
            assert client.get("/stats").json() == before
        answer.assert_not_called()


@pytest.mark.parametrize("value", ["true", "false", "0", "1", 0, 1, 0.0, 1.0, None, [], {}])
def test_stream_rejects_coercible_or_invalid_types(value):
    answer = Mock(side_effect=AssertionError("Pipeline must not run"))
    with RequestStore(":memory:") as store:
        with TestClient(create_app(pipeline=SimpleNamespace(answer=answer, store=store))) as client:
            before = client.get("/stats").json()
            response = client.post(CHAT, json={"messages": MESSAGES, "stream": value})
            assert response.status_code == 422
            assert any(error["loc"] == ["body", "stream"] for error in response.json()["detail"])
            assert client.get("/stats").json() == before
    answer.assert_not_called()


def test_stream_rejection_does_not_initialize_default_pipeline():
    with TestClient(create_app()) as client:
        before = client.get("/health").json()
        response = client.post(CHAT, json={"messages": MESSAGES, "stream": True})
        assert response.status_code == 400
        assert client.get("/health").json() == before
        assert before["pipeline_configured"] is False
        assert before["store_configured"] is False
