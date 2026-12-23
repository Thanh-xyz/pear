"""Exact role allowlist over in-process HTTP, without model or network calls."""
import socket
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from proxy.app import create_app

CHAT = "/v1/chat/completions"
INVALID_ROLES = [
    "", "User", "USER", "System", "Assistant", " user", "user ", "user\n",
    "tool", "function", "developer", "unknown", None, 1, 1.5, True, [], {},
]


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("Network forbidden in role contract tests")

    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", denied)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", denied)


@pytest.mark.parametrize("role", INVALID_ROLES)
@pytest.mark.parametrize("index", [0, 1, 2])
def test_invalid_role_anywhere_rejected_before_answer(role, index):
    pipeline = Mock(spec=["answer"])
    messages = [
        {"role": "user", "content": "Old question must not be replayed"},
        {"role": "assistant", "content": "Old answer"},
        {"role": "user", "content": "Final question"},
    ]
    messages[index]["role"] = role
    with TestClient(create_app(pipeline=pipeline)) as client:
        response = client.post(CHAT, json={"messages": messages})
    assert response.status_code == 422
    assert any(error["loc"] == ["body", "messages", index, "role"]
               for error in response.json()["detail"])
    pipeline.answer.assert_not_called()


@pytest.mark.parametrize("role", INVALID_ROLES)
def test_invalid_tail_does_not_initialize_lazy_pipeline(role):
    with TestClient(create_app()) as client:
        before = client.get("/health").json()
        response = client.post(CHAT, json={"messages": [
            {"role": "user", "content": "Old question"},
            {"role": role, "content": "Invalid tail"},
        ]})
        assert response.status_code == 422
        assert client.get("/health").json() == before
    assert before["pipeline_configured"] is False


def test_openapi_documents_exact_role_enum():
    role = create_app().openapi()["components"]["schemas"]["ChatMessage"]["properties"]["role"]
    assert role["type"] == "string"
    assert role["enum"] == ["system", "user", "assistant"]
