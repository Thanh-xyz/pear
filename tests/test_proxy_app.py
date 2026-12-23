"""Offline HTTP contract tests for the math tutor proxy."""
from __future__ import annotations

import re
import sys
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from proxy.app import app, create_app

CHAT = "/v1/chat/completions"
QUESTION = {"role": "user", "content": "Tính 6 × 7"}


@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("result", [
    {"answer": "private partial", "error": "PRIVATE_ERROR"},
    {"answer": "private partial", "error": False},
    {"answer": "private partial", "error": {}},
    {"answer": None}, {"answer": " \t"}, {}, None,
])
def test_failed_pipeline_result_returns_sanitized_error(mode, result):
    pipeline = Mock(spec=["answer"])
    pipeline.answer.return_value = result
    with TestClient(create_app(pipeline=pipeline)) as client:
        response = client.post(CHAT, json={"messages": [QUESTION], "mode": mode})
    assert response.status_code == 502
    assert response.json() == {"error": {
        "message": "The answer dependency failed to produce a valid response.",
        "type": "upstream_error", "param": None, "code": "pipeline_failed",
    }}
    assert "private" not in response.text.lower()


def test_pipeline_exception_returns_sanitized_error():
    pipeline = Mock(spec=["answer"])
    pipeline.answer.side_effect = RuntimeError("PRIVATE_EXCEPTION")
    with TestClient(create_app(pipeline=pipeline)) as client:
        response = client.post(CHAT, json={"messages": [QUESTION]})
        assert client.get("/health").status_code == 200
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "pipeline_failed"
    assert "PRIVATE_EXCEPTION" not in response.text


def test_default_health_and_empty_stats():
    with TestClient(app) as client:
        health = client.get("/health")
        stats = client.get("/stats")

    assert health.status_code == stats.status_code == 200
    assert health.json() == {
        "status": "ok",
        "pipeline_configured": False,
        "store_configured": False,
    }
    assert stats.json() == {
        "total_requests": 0,
        "tier_counts": {"local": 0, "flash": 0, "pro": 0},
        "tier_percentages": {"local": None, "flash": None, "pro": None},
        "total_cost_usd": None,
        "known_cost_usd": None,
        "unknown_cost_requests": 0,
        "latency_ms_p50": None,
        "latency_ms_p95": None,
        "cache_hits": 0,
        "cache_hit_rate": None,
        "estimated_savings_vs_always_pro_usd": None,
        "estimated_savings_pct": None,
    }


def test_health_and_stats_use_pipeline_or_matching_store():
    shared_store = Mock()
    shared_store.get_stats.return_value = {"total_requests": 3, "estimated_savings_pct": 50.0}
    for pipeline, explicit_store in (
        (SimpleNamespace(store=shared_store), None),
        (SimpleNamespace(store=shared_store), shared_store),
        (SimpleNamespace(store=None), shared_store),
    ):
        shared_store.get_stats.reset_mock()
        api = create_app(pipeline=pipeline, store=explicit_store, always_pro_cost_per_req=0.02)
        with TestClient(api) as client:
            assert client.get("/health").json() == {
                "status": "ok",
                "pipeline_configured": True,
                "store_configured": True,
            }
            response = client.get("/stats")
        assert response.status_code == 200
        assert response.json() == shared_store.get_stats.return_value
        shared_store.get_stats.assert_called_once_with(always_pro_cost_per_req=0.02)
        shared_store.close.assert_not_called()


def test_create_app_rejects_conflicting_stores():
    pipeline = SimpleNamespace(store=Mock())
    other_store = Mock()
    with pytest.raises(ValueError, match="Conflicting store"):
        create_app(pipeline=pipeline, store=other_store)


@pytest.mark.parametrize("empty_content", ["", " \t", "\u2003\u00a0"])
def test_auto_rejects_empty_last_user_without_replaying_older_question(empty_content):
    pipeline = Mock(spec=["answer"])
    with TestClient(create_app(pipeline=pipeline)) as client:
        response = client.post(CHAT, json={
            "model": "auto",
            "messages": [
                {"role": "user", "content": "Tính 6 × 7"},
                {"role": "user", "content": empty_content},
                {"role": "assistant", "content": "..."},
            ],
        })
    assert response.status_code == 400
    assert response.json() == {"detail": "A non-empty user message is required."}
    pipeline.answer.assert_not_called()


def test_auto_uses_last_user_message_and_returns_router_metadata():
    trace = [{"step": "solve", "tier": "flash"}]
    pipeline = Mock(spec=["answer"])
    pipeline.answer.return_value = {
        "tier": "flash",
        "answer": "Đáp án là 42.",
        "tokens_in": 15,
        "tokens_out": 6,
        "route_reason": "router",
        "cached": False,
        "cost_usd": 0.0003,
        "latency_ms": 50.5,
        "router_ms": 2.5,
        "mode": "full",
        "trace": trace,
    }
    messages = [
        {"role": "system", "content": "Gia sư Toán"},
        {"role": "user", "content": "Tính 2 + 2"},
        {"role": "assistant", "content": "4"},
        {"role": "user", "content": "  Tính 6 × 7\n"},
        {"role": "assistant", "content": "..."},
    ]
    with TestClient(create_app(pipeline=pipeline)) as client:
        before = int(time.time())
        response = client.post(CHAT, json={
            "model": "auto", "messages": messages, "temperature": None, "max_tokens": None,
        })
        after = int(time.time())

    assert response.status_code == 200
    pipeline.answer.assert_called_once_with("Tính 6 × 7", mode="full", force_tier=None)
    body = response.json()
    assert re.fullmatch(r"chatcmpl-[0-9a-f]{12}", body["id"])
    assert isinstance(body["created"], int) and before <= body["created"] <= after
    assert body["object"] == "chat.completion"
    assert body["model"] == "flash"
    assert body["choices"] == [{
        "index": 0,
        "message": {"role": "assistant", "content": "Đáp án là 42."},
        "finish_reason": "stop",
    }]
    assert body["usage"] == {"prompt_tokens": 15, "completion_tokens": 6, "total_tokens": 21}
    assert body["x_router"] == {
        "requested_model": "auto",
        "tier": "flash",
        "route_reason": "router",
        "cached": False,
        "cost_usd": 0.0003,
        "latency_ms": 50.5,
        "router_ms": 2.5,
        "mode": "full",
        "trace": trace,
    }


@pytest.mark.parametrize("tier", ["local", "flash", "pro"])
def test_forced_tier_hint_and_missing_telemetry(tier):
    pipeline = Mock(spec=["answer"])
    pipeline.answer.return_value = {"tier": tier, "answer": "Hãy thử cộng 6 bảy lần."}
    with TestClient(create_app(pipeline=pipeline)) as client:
        response = client.post(CHAT, json={"model": tier, "mode": "hint", "messages": [QUESTION]})

    assert response.status_code == 200
    pipeline.answer.assert_called_once_with(QUESTION["content"], mode="hint", force_tier=tier)
    body = response.json()
    assert body["model"] == tier
    assert body["usage"] == {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None}
    assert body["x_router"] == {
        "requested_model": tier,
        "tier": tier,
        "route_reason": None,
        "cached": False,
        "cost_usd": None,
        "latency_ms": None,
        "router_ms": None,
        "mode": "hint",
        "trace": [],
    }


@pytest.mark.parametrize("tokens_in,tokens_out,total,cost", [
    (None, 3, None, None),
    (4, None, None, None),
    (0, 0, 0, 0.0),
])
def test_usage_distinguishes_unknown_from_zero(tokens_in, tokens_out, total, cost):
    pipeline = Mock(spec=["answer"])
    pipeline.answer.return_value = {
        "tier": "local", "answer": "42", "cached": True, "cost_usd": cost,
        "tokens_in": tokens_in, "tokens_out": tokens_out,
    }
    with TestClient(create_app(pipeline=pipeline)) as client:
        response = client.post(CHAT, json={"messages": [QUESTION]})

    assert response.status_code == 200
    pipeline.answer.assert_called_once_with(QUESTION["content"], mode="full", force_tier=None)
    body = response.json()
    assert body["usage"] == {
        "prompt_tokens": tokens_in, "completion_tokens": tokens_out, "total_tokens": total,
    }
    assert body["x_router"]["cost_usd"] == cost
    assert body["x_router"]["cached"] is True


@pytest.mark.parametrize("payload,expected", [
    ({"model": "other", "messages": [QUESTION]}, ("model", "auto", "local", "flash", "pro")),
    ({"mode": "other", "messages": [QUESTION]}, ("mode", "full", "hint")),
    ({"messages": []}, ("user",)),
    ({"messages": [{"role": "assistant", "content": "42"}]}, ("user",)),
    ({"messages": [{"role": "user", "content": ""}]}, ("user",)),
    ({"messages": [{"role": "user", "content": " \t\n"}]}, ("user",)),
])
def test_bad_request_does_not_call_pipeline(payload, expected):
    pipeline = Mock(spec=["answer"])
    with TestClient(create_app(pipeline=pipeline)) as client:
        response = client.post(CHAT, json=payload)

    assert response.status_code == 400
    assert all(word in response.json()["detail"] for word in expected)
    pipeline.answer.assert_not_called()


@pytest.mark.parametrize("inject_store", [False, True])
def test_first_valid_chat_initializes_reusable_pipeline(monkeypatch, inject_store):
    store_factory = Mock()
    pipeline_factory = Mock()
    pipeline_factory.return_value.answer.return_value = {"tier": "local", "answer": "42"}
    monkeypatch.setitem(sys.modules, "proxy.store", SimpleNamespace(RequestStore=store_factory))
    monkeypatch.setitem(sys.modules, "proxy.pipeline", SimpleNamespace(ProxyPipeline=pipeline_factory))
    store = Mock() if inject_store else store_factory.return_value
    store.get_stats.return_value = {"total_requests": 2}

    with TestClient(create_app(store=store if inject_store else None)) as client:
        assert client.get("/health").json() == {
            "status": "ok", "pipeline_configured": False, "store_configured": inject_store,
        }
        assert client.post(CHAT, json={"messages": []}).status_code == 400
        pipeline_factory.assert_not_called()
        store_factory.assert_not_called()
        for _ in range(2):
            assert client.post(CHAT, json={"messages": [QUESTION]}).status_code == 200
        pipeline_factory.assert_called_once_with(store=store)
        assert client.get("/health").json()["pipeline_configured"] is True
        assert client.get("/stats").json() == {"total_requests": 2}
        store.get_stats.assert_called_once_with(always_pro_cost_per_req=None)

    if inject_store:
        store_factory.assert_not_called()
        store.close.assert_not_called()
    else:
        store_factory.assert_called_once_with(":memory:")
        store.close.assert_called_once_with()


def test_end_to_end_real_pipeline_store_and_stats_shape(tmp_path):
    from proxy.pipeline import ProxyPipeline
    from proxy.store import RequestStore
    from src.routers.base import ConstantRouter

    class FakeClient:
        def generate(self, prompt: str):
            return {
                "text": "Đáp án: 42",
                "input_tokens": 12,
                "output_tokens": 5,
                "thinking_tokens": 0,
                "cost_usd": 0.001,
                "latency_s": 0.05,
            }

    empty_keys = set(TestClient(create_app()).get("/stats").json().keys())
    with RequestStore(tmp_path / "e2e.db") as store:
        pipeline = ProxyPipeline(
            router=ConstantRouter(1),
            store=store,
            client_factory=lambda tier: FakeClient(),
        )
        with TestClient(create_app(pipeline=pipeline, always_pro_cost_per_req=0.01)) as client:
            r1 = client.post(CHAT, json={"model": "auto", "messages": [QUESTION]})
            r2 = client.post(CHAT, json={"model": "auto", "messages": [QUESTION]})
            stats = client.get("/stats").json()

    assert r1.status_code == r2.status_code == 200
    assert r1.json()["x_router"]["cached"] is False
    assert r2.json()["x_router"]["cached"] is True
    assert set(stats.keys()) == empty_keys
    assert stats["total_requests"] == 2
    assert stats["cache_hits"] == 1
    assert stats["total_cost_usd"] == pytest.approx(0.001)
    assert stats["unknown_cost_requests"] == 0
