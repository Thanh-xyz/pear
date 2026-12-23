"""Generation options are rejected, not silently applied; ASGI-only checks."""
import asyncio
import socket
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from proxy.app import create_app
from proxy.pipeline import ProxyPipeline
from proxy.store import RequestStore
from src.cache import SemanticCache

CHAT = "/v1/chat/completions"
MESSAGES = [{"role": "user", "content": "Synthetic question 21"}]
MODELS = ["auto", "local", "flash", "pro"]
NULL_OPTIONS = [{}, {"temperature": None}, {"max_tokens": None},
                {"temperature": None, "max_tokens": None}]
BAD_OPTIONS = [{"temperature": 0}, {"temperature": 0.2}, {"max_tokens": 0},
               {"max_tokens": 50}, {"temperature": 0.2, "max_tokens": 50},
               {"temperature": None, "max_tokens": 50},
               {"temperature": 0.2, "max_tokens": None}]


@pytest.fixture(autouse=True)
def deny_network(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("Network forbidden in generation option tests")

    for name in ("connect", "connect_ex"):
        monkeypatch.setattr(socket.socket, name, denied)
    for name in ("getaddrinfo", "create_connection"):
        monkeypatch.setattr(socket, name, denied)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", denied)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", denied)


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("options", NULL_OPTIONS)
def test_omitted_or_null_preserves_pipeline_contract(model, mode, options):
    tier = "flash" if model == "auto" else model
    answer = Mock(return_value={"tier": tier, "answer": "Synthetic answer"})
    with TestClient(create_app(pipeline=SimpleNamespace(answer=answer))) as client:
        response = client.post(CHAT, json={
            "model": model, "mode": mode, "messages": MESSAGES, **options,
        })
    assert response.status_code == 200
    assert response.json()["model"] == tier
    assert response.json()["x_router"]["mode"] == mode
    answer.assert_called_once_with(
        "Synthetic question 21", mode=mode,
        force_tier=None if model == "auto" else model,
    )


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("options", BAD_OPTIONS)
def test_rejection_has_no_pipeline_router_client_store_or_cache_effect(model, mode, options):
    router = SimpleNamespace(route=Mock(return_value=[1]))
    factory = Mock(side_effect=AssertionError("Client creation forbidden"))
    encoder = Mock(return_value=[1.0, 0.0])
    with RequestStore(":memory:") as store:
        pipeline = ProxyPipeline(
            router=router, store=store, client_factory=factory,
            cache=SemanticCache(encoder=encoder),
        )
        # Pre-existing cache state must survive invalid requests. The next
        # accepted auto request must still hit it without creating a client.
        pipeline._caches[mode].put("Synthetic question 21", "Seeded answer", "flash")
        encoder.reset_mock()
        for cache in pipeline._caches.values():
            cache.get = Mock(wraps=cache.get)
            cache.put = Mock(wraps=cache.put)
        pipeline.answer = Mock(wraps=pipeline.answer)
        with TestClient(create_app(pipeline=pipeline)) as client:
            before = client.get("/stats").json()
            health = client.get("/health").json()
            response = client.post(CHAT, json={
                "model": model, "mode": mode, "messages": MESSAGES, **options,
            })
            assert response.status_code == 400
            detail = response.json()["detail"]
            assert "Unsupported generation options" in detail
            assert "null" in detail
            for name, value in options.items():
                if value is not None:
                    assert name in detail
            assert client.get("/stats").json() == before
            assert client.get("/health").json() == health
            pipeline.answer.assert_not_called()
            router.route.assert_not_called()
            factory.assert_not_called()
            encoder.assert_not_called()
            for cache in pipeline._caches.values():
                cache.get.assert_not_called()
                cache.put.assert_not_called()
            valid = client.post(CHAT, json={"messages": MESSAGES, "mode": mode})
            assert valid.status_code == 200
            assert valid.json()["choices"][0]["message"]["content"] == "Seeded answer"
            assert valid.json()["x_router"]["cached"] is True
            assert client.get("/stats").json()["total_requests"] == before["total_requests"] + 1
            router.route.assert_not_called()
            factory.assert_not_called()


@pytest.mark.parametrize("options", BAD_OPTIONS)
def test_rejection_precedes_lazy_pipeline_and_store_creation(monkeypatch, options):
    factory = Mock(side_effect=AssertionError("Pipeline construction forbidden"))
    store_factory = Mock(side_effect=AssertionError("Store construction forbidden"))
    monkeypatch.setitem(sys.modules, "proxy.pipeline", SimpleNamespace(ProxyPipeline=factory))
    monkeypatch.setitem(sys.modules, "proxy.store", SimpleNamespace(RequestStore=store_factory))
    with TestClient(create_app()) as client:
        before = client.get("/health").json()
        assert before["pipeline_configured"] is False
        assert before["store_configured"] is False
        assert client.post(CHAT, json={"messages": MESSAGES, **options}).status_code == 400
        assert client.get("/health").json() == before
    factory.assert_not_called()
    store_factory.assert_not_called()


def test_openai_sdk_generation_options_over_asgi():
    openai = pytest.importorskip("openai", reason="Optional SDK absent; SDK check not verified")
    answer = Mock(return_value={"tier": "local", "answer": "Synthetic answer"})
    app = create_app(pipeline=SimpleNamespace(answer=answer))

    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as http:
            async with openai.AsyncOpenAI(
                api_key="offline-placeholder", base_url="http://offline.invalid/v1",
                http_client=http, max_retries=0,
            ) as client:
                for options in BAD_OPTIONS:
                    with pytest.raises(openai.BadRequestError) as caught:
                        await client.chat.completions.create(model="auto", messages=MESSAGES, **options)
                    assert caught.value.status_code == 400
                answer.assert_not_called()
                for options in NULL_OPTIONS:
                    result = await client.chat.completions.create(
                        model="local", messages=MESSAGES, **options,
                    )
                    assert result.choices[0].message.content == "Synthetic answer"
                assert answer.call_count == len(NULL_OPTIONS)

    asyncio.run(scenario())
