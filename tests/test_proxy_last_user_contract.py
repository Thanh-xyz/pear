"""Last-user selection contract through ASGI only; no live clients or transport."""
import socket
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from proxy.app import create_app

CHAT = "/v1/chat/completions"
OLD = {"role": "user", "content": "Old question must not be replayed"}
TRAILING = [
    {"role": "assistant", "content": "Trailing assistant"},
    {"role": "system", "content": "Trailing system"},
]
INVALID_MESSAGES = [
    [],
    TRAILING,
    [{"role": "user", "content": ""}],
    [OLD, {"role": "user", "content": ""}],
    [OLD, {"role": "user", "content": " \t\n\r "}],
    [OLD, {"role": "user", "content": "\u2003\u00a0"}, *TRAILING],
    [OLD, {"role": "user", "content": ""}, *TRAILING],
]


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("External transport is forbidden")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", blocked)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", blocked)


class GuardedPipeline:
    """Tripwires distinguish pipeline/client access from telemetry writes."""

    def __init__(self):
        self.store = SimpleNamespace(log_request=Mock())
        self.answer = Mock(side_effect=AssertionError("Pipeline must not run"))
        self.client_accesses = 0

    @property
    def client(self):
        self.client_accesses += 1
        raise AssertionError("Model client must not be accessed")


@pytest.mark.parametrize("model", ["auto", "local", "flash", "pro"])
@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("messages", INVALID_MESSAGES)
def test_invalid_last_user_has_no_pipeline_client_or_telemetry(model, mode, messages):
    pipeline = GuardedPipeline()
    with TestClient(create_app(pipeline=pipeline)) as client:
        response = client.post(CHAT, json={
            "model": model, "mode": mode, "messages": messages,
        })
    assert response.status_code == 400
    assert response.json() == {"detail": "A non-empty user message is required."}
    pipeline.answer.assert_not_called()
    pipeline.store.log_request.assert_not_called()
    assert pipeline.client_accesses == 0


@pytest.mark.parametrize("messages", INVALID_MESSAGES)
def test_invalid_last_user_does_not_initialize_default_pipeline(messages):
    with TestClient(create_app()) as client:
        before = client.get("/health").json()
        response = client.post(CHAT, json={"messages": messages})
        assert response.status_code == 400
        assert client.get("/health").json() == before
    assert before == {
        "status": "ok", "pipeline_configured": False, "store_configured": False,
    }


@pytest.mark.parametrize("trailing", [[], TRAILING[:1], TRAILING[1:], TRAILING])
@pytest.mark.parametrize("mode", ["full", "hint"])
def test_valid_last_user_wins_over_older_user_and_non_user_tail(trailing, mode):
    answer = Mock(return_value={"tier": "flash", "answer": "Offline answer"})
    pipeline = SimpleNamespace(answer=answer)
    with TestClient(create_app(pipeline=pipeline)) as client:
        response = client.post(CHAT, json={
            "mode": mode,
            "messages": [OLD, {"role": "user", "content": " \tFinal question\n "}, *trailing],
        })
    assert response.status_code == 200
    answer.assert_called_once_with("Final question", mode=mode, force_tier=None)
    assert response.json()["choices"] == [{
        "index": 0,
        "message": {"role": "assistant", "content": "Offline answer"},
        "finish_reason": "stop",
    }]
