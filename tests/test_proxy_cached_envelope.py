"""AP487: server cache envelope validation, distinct from AP454 demo parsing."""
from types import SimpleNamespace
from unittest.mock import Mock
import socket
import sys

import pytest
from fastapi.testclient import TestClient

from proxy.app import create_app


SECRET = "PRIVATE_PIPELINE_PAYLOAD"
CHAT = "/v1/chat/completions"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Real pipeline or network resolution forbidden")

    monkeypatch.setitem(sys.modules, "proxy.pipeline", SimpleNamespace(ProxyPipeline=forbidden))
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)


def post_result(result, mode):
    pipeline = Mock(spec=["answer"])
    pipeline.answer.return_value = result
    with TestClient(create_app(pipeline=pipeline)) as client:
        response = client.post(CHAT, json={
            "mode": mode, "messages": [{"role": "user", "content": "Question"}],
        })
    pipeline.answer.assert_called_once_with("Question", mode=mode, force_tier=None)
    return response


@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("cache_fields,expected", [
    ({"cached": True}, True), ({"cached": False}, False), ({}, False),
], ids=["hit", "miss", "missing"])
def test_boolean_or_missing_cache_preserves_other_contracts(mode, cache_fields, expected):
    trace = [{"step": "solve", "attempt": 0, "cost_usd": None,
              "text": SECRET, "future": {"answer": SECRET}}]
    result = {
        "tier": "flash", "answer": "Public answer", **cache_fields,
        "tokens_in": 0, "tokens_out": 3, "cost_usd": None,
        "latency_ms": 0, "router_ms": 2.5, "trace": trace,
    }
    response = post_result(result, mode)
    assert response.status_code == 200
    body = response.json()
    assert body["x_router"]["cached"] is expected
    assert body["usage"] == {"prompt_tokens": 0, "completion_tokens": 3, "total_tokens": 3}
    assert body["x_router"]["cost_usd"] is None
    assert body["x_router"]["latency_ms"] == 0
    assert body["x_router"]["router_ms"] == 2.5
    assert body["choices"][0]["message"]["content"] == "Public answer"
    if mode == "hint":
        assert SECRET not in response.text
        assert body["x_router"]["trace"] == [
            {"step": "solve", "attempt": 0, "cost_usd": None},
        ]
    else:
        assert body["x_router"]["trace"] == trace
    assert result["trace"] == trace
    assert ("cached" in result) == bool(cache_fields)


@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("cached", [
    "false", "true", "", SECRET, 0, 1, -1, 0.0, 1.0, None,
    [], [SECRET], {}, {"answer": SECRET}, (), (SECRET,), set(), {SECRET},
], ids=["false-string", "true-string", "empty-string", "private-string",
        "zero", "one", "negative", "float-zero", "float-one", "null",
        "empty-list", "list", "empty-dict", "dict", "empty-tuple", "tuple",
        "empty-set", "set"])
def test_wrong_cache_type_is_fixed_safe_internal_error(cached, mode):
    response = post_result({
        "tier": "flash", "answer": SECRET, "cached": cached,
        "trace": [{"text": SECRET}],
    }, mode)
    assert response.status_code == 500
    assert response.json() == {"detail": "Invalid pipeline cache metadata."}
    assert SECRET not in response.text
    assert "choices" not in response.json()
    assert "x_router" not in response.json()


@pytest.mark.parametrize("mode", ["full", "hint"])
def test_cache_object_is_never_truth_tested_or_rendered(mode):
    calls = []

    class HostileCache:
        def __bool__(self):
            calls.append("bool")
            raise RuntimeError(SECRET)

        def __repr__(self):
            calls.append("repr")
            raise RuntimeError(SECRET)

        def __str__(self):
            calls.append("str")
            raise RuntimeError(SECRET)

    response = post_result({"tier": "flash", "answer": SECRET, "cached": HostileCache()}, mode)
    assert response.status_code == 500
    assert response.json() == {"detail": "Invalid pipeline cache metadata."}
    assert SECRET not in response.text
    assert calls == []
