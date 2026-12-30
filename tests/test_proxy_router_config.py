"""Offline tests for opt-in, lazy PhoBERT router configuration."""
from __future__ import annotations


import pytest
from fastapi.testclient import TestClient

from proxy.app import create_app


def _request(client):
    return client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "Tính 2 + 2"}]},
    )


def test_without_router_configuration_preserves_default_pipeline(monkeypatch):
    for key in ("PROXY_ROUTER_DIR", "PROXY_ROUTER_BACKEND", "PROXY_THRESHOLD"):
        monkeypatch.delenv(key, raising=False)
    captured = {}

    class Pipeline:
        def __init__(self, **kwargs):
            captured.update(kwargs)
            self.store = kwargs["store"]

        def answer(self, question, **kwargs):
            return {"answer": "4", "tier": "pro", "cost_usd": None,
                    "latency_ms": 1, "router_ms": 0, "trace": []}

    monkeypatch.setattr("proxy.pipeline.ProxyPipeline", Pipeline, raising=False)
    with TestClient(create_app()) as client:
        response = _request(client)
    assert response.status_code == 200
    assert set(captured) == {"store"}


def test_configured_router_is_built_lazily_with_explicit_settings(monkeypatch):
    monkeypatch.setenv("PROXY_ROUTER_DIR", "models/phobert_router_dir")
    monkeypatch.delenv("PROXY_ROUTER_BACKEND", raising=False)
    monkeypatch.setenv("PROXY_THRESHOLD", "0.63")
    events = []

    class Router:
        def __init__(self, **kwargs):
            events.append(("router", kwargs))

    class Pipeline:
        def __init__(self, **kwargs):
            events.append(("pipeline", kwargs))
            self.store = kwargs["store"]

        def answer(self, question, **kwargs):
            return {"answer": "4", "tier": "local", "cost_usd": None,
                    "latency_ms": 1, "router_ms": 0, "trace": []}

    monkeypatch.setattr("src.routers.phobert.PhoBERTRouter", Router)
    monkeypatch.setattr("proxy.pipeline.ProxyPipeline", Pipeline)
    app = create_app()
    assert events == []
    with TestClient(app) as client:
        assert _request(client).status_code == 200
    assert events[0] == ("router", {
        "model_dir": "models/phobert_router_dir", "backend": "pytorch_int8",
        "word_segment": False, "max_length": 256,
    })
    assert events[1][0] == "pipeline"
    assert events[1][1]["threshold"] == pytest.approx(0.63)
    assert events[1][1]["router"] is not None


@pytest.mark.parametrize("key,value", [
    ("PROXY_THRESHOLD", "not-a-number"),
    ("PROXY_THRESHOLD", "1.01"),
    ("PROXY_ROUTER_DIR", "   "),
])
def test_invalid_router_configuration_fails_clearly(monkeypatch, key, value):
    monkeypatch.delenv("PROXY_ROUTER_DIR", raising=False)
    monkeypatch.delenv("PROXY_ROUTER_BACKEND", raising=False)
    monkeypatch.delenv("PROXY_THRESHOLD", raising=False)
    monkeypatch.setenv(key, value)
    with pytest.raises(ValueError, match=key):
        create_app()


@pytest.mark.parametrize("backend,match", [
    ("unknown", "PROXY_ROUTER_BACKEND"),
    ("pytorch_int8", "PROXY_ROUTER_DIR is required"),
])
def test_backend_setting_without_router_dir_fails_clearly(monkeypatch, backend, match):
    monkeypatch.delenv("PROXY_ROUTER_DIR", raising=False)
    monkeypatch.setenv("PROXY_ROUTER_BACKEND", backend)
    monkeypatch.delenv("PROXY_THRESHOLD", raising=False)
    with pytest.raises(ValueError, match=match):
        create_app()
